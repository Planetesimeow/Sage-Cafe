"""Verify a disposable HTTP deployment before and after restarting its container."""
from http.client import HTTPConnection
from urllib.parse import urlencode, urlsplit
import argparse
import json
import re
import secrets
import time
from pathlib import Path


def run(url,phase,credentials):
    target=urlsplit(url)
    if target.scheme!='http' or target.hostname not in ('localhost','127.0.0.1'):
        raise ValueError('Use only a disposable loopback instance.')
    def request(path,*,body=None,cookie='',owner=''):
        cn=HTTPConnection(target.hostname,target.port,timeout=5)
        headers={'Origin':url,'Cookie':cookie}
        if owner:headers['X-Cafe-Account']=owner
        if body is not None:
            form=path.startswith('/account/')
            headers['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
            body=(urlencode(body) if form else json.dumps(body)).encode()
        try:
            cn.request('POST' if body else 'GET',path,body,headers)
            response=cn.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        finally:cn.close()
    for _ in range(60):
        try:
            if request('/healthz')[0]==200:break
        except OSError:pass
        time.sleep(.5)
    else:raise RuntimeError('Instance failed readiness.')
    assert request('/')[0]==303
    assert request('/api/practice/session')[0]==401
    if phase=='create':
        user={'username':'qa-'+secrets.token_hex(6),'password':secrets.token_urlsafe(24)}
        credentials.write_text(json.dumps(user)); credentials.chmod(0o600)
        action='register'
    else:
        user=json.loads(credentials.read_text()); action='login'
    status,headers,_=request('/account/'+action,body=user)
    assert status==303,(action,status)
    cookie=headers['Set-Cookie'].split(';')[0]
    status,_,page=request('/',cookie=cookie)
    assert status==200
    match=re.search(rb'id="cafe-account-data">(.*?)</script>',page)
    assert match
    boot=json.loads(match[1]);owner=boot['id']
    task={'id':'practice-today','title':'复习日语','due':'2028-01-10'}
    if phase=='create':
        doc={'version':1,'entryYear':2028,'schools':[],'exams':[],'tasks':[task],'prefs':{}}
        data={'book':'personal.2028','bookRevision':0,'document':doc,'snapshot':{'year':2028,'tasks':[task]}}
        status,_,body=request('/api/practice/sync',body=data,cookie=cookie,owner=owner)
        assert status==200 and json.loads(body)['bookRevision']==1
    else:
        assert boot['books']['personal.2028']['document']['tasks']==[task]
    assert request('/account/logout',body={'account':owner},cookie=cookie)[0]==303
    assert request('/api/practice/session',cookie=cookie,owner=owner)[0]==401
    print('Cloud account and persistent handbook check passed:',phase)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('url')
    parser.add_argument('phase',choices=['create','verify'])
    parser.add_argument('credentials',type=Path)
    args=parser.parse_args()
    run(args.url,args.phase,args.credentials)
