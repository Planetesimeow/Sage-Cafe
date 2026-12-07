"""Build the shipping image and verify a disposable account across container replacement."""
from pathlib import Path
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
    tag='sage-cafe-check-'+secrets.token_hex(6)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    command('docker','compose','config','--quiet',env={**os.environ,'CAFE_DOMAIN':'cafe.example.test'})
    command('docker','build','--tag',tag,'.')
    try:
        volume=command('docker','volume','create',capture_output=True,text=True).stdout.strip()
        try:
            with tempfile.TemporaryDirectory(prefix='sage-check-') as tmp:
                credentials=str(Path(tmp)/'account.json')
                for phase in ('create','verify'):
                    try:
                        command('docker','run','--detach','--name',tag,'--publish',f'127.0.0.1:{port}:8080',
                                '--env','CAFE_PUBLIC_ORIGIN='+url,'--volume',volume+':/data',tag,'--no-jobs')
                        command(sys.executable,'tests/cloud_smoke.py',url,phase,credentials)
                    except subprocess.CalledProcessError:
                        command('docker','logs',tag,check=False)
                        raise
                    finally:
                        command('docker','rm','--force',tag,check=False)
        finally:
            command('docker','volume','rm',volume,check=False)
    finally:
        command('docker','image','rm',tag,check=False)


if __name__=='__main__':
    main()
