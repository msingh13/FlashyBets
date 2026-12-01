"""Stay awake before morning deadlines instead of queueing a build at delivery time."""
import json,os,subprocess,time
from datetime import datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import discord_publish

TORONTO=ZoneInfo('America/Toronto')

def in_window(now):
    local=now.astimezone(TORONTO)
    return 75 <= local.hour*60+local.minute < 200  # 01:15 through 03:19


def checkpoint():
    path=Path(os.environ['DISCORD_STATE'])
    if not path.exists():return
    directory=path.parent
    def git(*args):
        return subprocess.run(['git','-C',str(directory),*args],check=True,capture_output=True)
    git('config','user.name','github-actions[bot]')
    git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
    git('add',path.name)
    changed=subprocess.run(['git','-C',str(directory),'diff','--cached','--quiet']).returncode
    if changed:
        git('commit','-m','Preserve morning delivery and confirmed results')
        git('push','origin','HEAD:refs/heads/discord-data')


def refresh_snapshot():
    root=Path(os.environ['PUBLISH_DIR']).resolve().parent
    # Only the disposable checkout is reset. Durable delivery history is separate.
    subprocess.run(['git','-C',str(root),'fetch','origin','model-data'],check=True,capture_output=True)
    subprocess.run(['git','-C',str(root),'reset','--hard','FETCH_HEAD'],check=True,capture_output=True)


def main():
    stay=os.getenv('MORNING_WINDOW')=='true' and in_window(datetime.now(timezone.utc))
    while True:
        error=None
        try:
            try:
                refresh_snapshot()
            except subprocess.CalledProcessError:
                print('Snapshot fetch failed; results can still use confirmed event finals.',flush=True)
            discord_publish.main()
        except Exception as exc:
            error=exc
            print('Delivery pass failed; recorded successes will be preserved. Retrying automatically.',flush=True)
        finally:
            checkpoint()
        if not stay or not in_window(datetime.now(timezone.utc)):
            if error:raise RuntimeError('Delivery failed; next scheduled run will retry') from None
            return
        # A live runner checks deadlines every 30 seconds, independent of Pages builds.
        time.sleep(30)

if __name__=='__main__':main()
