import asyncio,json
from datetime import datetime,timezone
from unittest.mock import patch
from app import results,store,service
from app.demo import games


def test_event_id_recovery_settles_only_recorded_forecast(tmp_path):
    db=tmp_path/'db'
    g=games('nba','2026-10-19')[0]
    g.update(mode='live',start='2026-10-19T23:00:00Z',state='pre')
    service.enrich(g,db)
    store.capture(g,db,at='2026-10-19T12:00:00Z')
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'header':{'competitions':[{'status':{'type':{'completed':True}},'competitors':[
            {'homeAway':'home','score':'112'},{'homeAway':'away','score':'105'}]}]}}
    async def get(*args,**kwargs):
        assert kwargs['params']['event']==g['id']
        return Response()
    with patch('httpx.AsyncClient.get',side_effect=get):
        assert asyncio.run(results.settle_pending('nba',db))==1
    with store.connect(db) as c:
        rows=c.execute('SELECT * FROM forecasts').fetchall()
    assert len(rows)==1
    assert json.loads(rows[0]['result'])['home_score']==112
    assert rows[0]['captured']=='2026-10-19T12:00:00Z'


def test_partial_publish_updates_learning_and_tracker(tmp_path):
    import publish
    from unittest.mock import AsyncMock
    now=datetime.now(timezone.utc)
    target=('nba',now.date().isoformat())
    with patch.object(publish,'refresh_targets',return_value=[target]),patch.object(publish,'publish_board',new_callable=AsyncMock),patch('app.results.settle_pending',new_callable=AsyncMock) as settle,patch('app.learning.audit') as calibration,patch('app.win_probability.audit') as rating:
        assert asyncio.run(publish.publish(tmp_path/'data',tmp_path/'state.json',str(tmp_path/'db'),True))
    settle.assert_awaited_once()
    calibration.assert_called_once()
    rating.assert_called_once()
    assert (tmp_path/'data/nba-tracker.json').exists()
    assert (tmp_path/'data/flashy-ai.json').exists()


def test_soccer_recovery_preserves_regulation_adapter(tmp_path):
    from unittest.mock import AsyncMock
    db=tmp_path/'db'
    g=games('ucl','2026-10-19')[0]
    g.update(mode='live',sport='ucl',start='2026-10-19T23:00:00Z',state='pre')
    service.enrich(g,db)
    store.capture(g,db,at='2026-10-19T12:00:00Z')
    final=dict(g,state='post',home_score=1,away_score=1)
    with patch('app.providers.live_games',new_callable=AsyncMock,return_value=[final]) as adapter:
        assert asyncio.run(results.settle_pending('ucl',db))==1
    adapter.assert_awaited_once_with('ucl','2026-10-19')
    with store.connect(db) as c:row=c.execute('SELECT result FROM forecasts').fetchone()
    assert json.loads(row['result'])['home_score']==1
