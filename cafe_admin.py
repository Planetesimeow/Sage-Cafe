"""Local owner console for applicant news, exam revisions and the café clock."""
import argparse
from getpass import getpass
import cafe_accounts
from contextlib import closing
from pathlib import Path
import json

from cafe_server import ROOT, connection
import cafe_exam_news
import cafe_handbook as hb
import weekly_sources


def main():
    parser=argparse.ArgumentParser(description='鼠尾草咖啡厅 · 本地资料与定时任务')
    parser.add_argument('--db',type=Path,default=ROOT/'var/practice.sqlite3')
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--reviews',action='store_true',help='显示待核公告与考试变更')
    action.add_argument('--approve',metavar='ID')
    action.add_argument('--reject',metavar='ID')
    action.add_argument('--status',action='store_true',help='显示日本时间与队列状态')
    action.add_argument('--school',metavar='SCHOOL_ID',help='读取交接包原始候选及出处')
    action.add_argument('--reset-password',metavar='USERNAME',help='重设账户密码并注销已有会话')
    args=parser.parse_args()
    if not args.db.is_file():parser.error('找不到本地咖啡厅数据库。')
    with closing(connection(args.db)) as db:
        if args.reset_password:
            password=getpass('新密码（至少 12 个字符）：')
            if password!=getpass('再输入一次：'):parser.error('两次密码不同。')
            try:cafe_accounts.reset_password(db,args.reset_password,password)
            except cafe_accounts.AccountError as exc:parser.error(str(exc))
            print('密码已更新。')
            return
        if args.status:
            out={'tokyo':hb.local_now().isoformat(timespec='seconds'),'edition':hb.service_day(hb.local_now()),
                 'synced_handbooks':db.execute('SELECT count(*) FROM cafe_handbooks').fetchone()[0],
                 'jobs':[dict(r) for r in db.execute('SELECT kind,state,count(*) AS count FROM cafe_jobs GROUP BY kind,state')],
                 'source_retries':[dict(r) for r in db.execute('SELECT scope,url,retry_at,problem FROM weekly_documents WHERE retry_at IS NOT NULL ORDER BY retry_at LIMIT 40')]}
        elif args.reviews:
            pending=weekly_sources.pending_reviews(db)
            exam=[{**dict(r),'before':json.loads(r['before']),'proposed':json.loads(r['proposed'])} for r in db.execute("SELECT * FROM exam_revisions WHERE state='pending'")]
            out={'announcements':pending,'exam_changes':exam}
        elif args.school:
            out=[json.loads(r[0]) for r in db.execute('SELECT raw_fact FROM intake_candidates WHERE entry_year=2028 AND scope_id=?',(args.school,))]
        else:
            key=args.approve or args.reject
            if db.execute('SELECT 1 FROM exam_revisions WHERE id=?',(key,)).fetchone():cafe_exam_news.decide(db,key,bool(args.approve),hb.local_now())
            else:weekly_sources.decide(db,key,bool(args.approve),hb.local_now())
            out={'id':key,'decision':'approved' if args.approve else 'rejected'}
        print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
