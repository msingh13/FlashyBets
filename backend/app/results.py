"""Settle recorded games from confirmed finals, with event-ID fallback."""
import asyncio,json
from datetime import datetime,timezone


def final_scores(event):
    for comp in event.get('competitions', []):
        if not comp.get('status', event.get('status', {})).get('type', {}).get('completed'):
            continue
        teams = {c.get('homeAway'): c for c in comp.get('competitors', [])}
        if not all(s in teams for s in ('home', 'away')):
            continue
        def score(side):
            value = teams[side]['score']
            return int(float(value.get('value') if isinstance(value, dict) else value))
        try:
            h,a=score('home'),score('away')
            if min(h,a)>=0:return h,a
        except (KeyError,TypeError,ValueError):
            continue
    return None


async def settle_pending(sport,path=None):
    import httpx
    from . import store
    from .providers import BASE,PATHS
    with store.connect(path) as c:
        rows=c.execute('SELECT payload FROM forecasts WHERE sport=? AND mode=\'live\' AND result IS NULL',(sport,)).fetchall()
    games=[json.loads(r['payload']) for r in rows]
    games=[g for g in games if store.instant(g['start'])<datetime.now(timezone.utc)]
    from .sports import SOCCER
    if sport in SOCCER:
        # Preserve the soccer adapter's explicit 90-minute/extra-time safeguards.
        from .providers import live_games,localday
        recovered=0
        for day in sorted({localday(g['start']) for g in games}):
            for final in await live_games(sport,day):
                if final.get('state')=='post':
                    store.settle(final,path)
                    recovered+=1
        return recovered
    if sport not in PATHS:return 0
    semaphore=asyncio.Semaphore(6)
    async with httpx.AsyncClient(timeout=20) as client:
        async def settle_one(g):
            async with semaphore:
                try:
                    response=await client.get(BASE+PATHS[sport]+'/summary',params={'event':g['id']})
                    response.raise_for_status()
                    result=final_scores(response.json().get('header', {}))
                except (httpx.HTTPError,ValueError):
                    return 0
                if not result:return 0
                store.settle(dict(g,state='post',home_score=result[0],away_score=result[1],source='ESPN confirmed event final'),path)
                return 1
        return sum(await asyncio.gather(*(settle_one(g) for g in games)))
