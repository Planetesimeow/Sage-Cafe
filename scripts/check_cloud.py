"""Check a disposable account across container replacement and snapshot restoration."""
from pathlib import Path
import argparse
import os
import secrets
import socket
import subprocess
import sys
import tempfile


ROOT=Path(__file__).resolve().parents[1]


def command(*args,check=True,**kwargs):
    return subprocess.run(args,cwd=ROOT,check=check,**kwargs)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', help='验证已存在的咖啡厅镜像')
    args=parser.parse_args()
    tag='sage-cafe-check-'+secrets.token_hex(6)
    image=args.image or tag
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    command('docker','compose','config','--quiet',env={**os.environ,'CAFE_DOMAIN':'cafe.example.test'})
    if not args.image:
        command('docker','build','--tag',image,'.')
    try:
        volume=command('docker','volume','create',capture_output=True,text=True).stdout.strip()
        restored=None
        try:
            with tempfile.TemporaryDirectory(prefix='sage-check-') as tmp:
                credentials=str(Path(tmp)/'account.json')
                for phase in ('create','verify','restore'):
                    active_volume=restored if phase=='restore' else volume
                    try:
                        command('docker','run','--detach','--name',tag,'--publish',f'127.0.0.1:{port}:8080',
                                '--env','CAFE_PUBLIC_ORIGIN='+url,'--volume',active_volume+':/data',image,'--no-jobs')
                        command(sys.executable,'tests/cloud_smoke.py',url,'verify' if phase=='restore' else phase,credentials)
                        if phase=='create':
                            snapshot=command(sys.executable,'deploy/backup.py','save',tag,tmp,
                                             stdout=subprocess.PIPE,text=True).stdout.strip()
                            restored=command(sys.executable,'deploy/backup.py','restore',image,snapshot,
                                             stdout=subprocess.PIPE,text=True).stdout.strip()
                    except subprocess.CalledProcessError:
                        command('docker','logs',tag,check=False)
                        raise
                    finally:
                        command('docker','rm','--force',tag,check=False)
        finally:
            if restored:
                command('docker','volume','rm',restored,check=False)
            command('docker','volume','rm',volume,check=False)
    finally:
        if not args.image:
            command('docker','image','rm',image,check=False)


if __name__=='__main__':
    main()
