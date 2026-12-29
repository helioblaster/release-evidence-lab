"""Offline release evidence starter. Python 3.10+; SQLite."""
import argparse
import json
import sqlite3
import sys

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS builds (
    id TEXT PRIMARY KEY, artifact TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cases (
    build TEXT REFERENCES builds(id), name TEXT NOT NULL, expected TEXT NOT NULL,
    PRIMARY KEY (build, name)
);
CREATE TABLE IF NOT EXISTS executions (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, build TEXT NOT NULL, name TEXT NOT NULL,
    observed TEXT NOT NULL, note TEXT NOT NULL,
    FOREIGN KEY(build,name) REFERENCES cases(build,name)
);
CREATE TABLE IF NOT EXISTS defects (
    build TEXT NOT NULL, id TEXT NOT NULL, name TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('blocking','minor')),
    steps TEXT NOT NULL, raised_after INTEGER NOT NULL, closed_by INTEGER REFERENCES executions(seq),
    PRIMARY KEY(build,id),
    FOREIGN KEY(build,name) REFERENCES cases(build,name)
);
"""
LATEST = """
WITH latest AS (
 SELECT name, MAX(seq) AS seq FROM executions WHERE build=? GROUP BY name
)
SELECT c.name, c.expected, e.observed, e.seq,
 CASE WHEN e.seq IS NULL THEN 'MISSING'
      WHEN c.expected=e.observed THEN 'PASS' ELSE 'FAIL' END AS status
FROM cases c LEFT JOIN latest l ON l.name=c.name
LEFT JOIN executions e ON e.seq=l.seq WHERE c.build=? ORDER BY c.name
"""

def nonempty(value):
    if not value.strip() or len(value) > 500:
        raise ValueError("expected nonempty text of at most 500 characters")
    return value

def mutable(db, build):
    row = db.execute("SELECT approved FROM builds WHERE id=?", (build,)).fetchone()
    if row is None:
        raise ValueError("unknown build")
    if row[0]:
        raise ValueError("approved build is frozen")

def rows(db, sql, args):
    return [dict(r) for r in db.execute(sql,args)]

def report(db, build):
    item=db.execute("SELECT * FROM builds WHERE id=?", (build,)).fetchone()
    if item is None:
        raise ValueError("unknown build")
    cases=rows(db,LATEST,(build,build))
    defects=rows(db,"SELECT id,name,severity,steps,raised_after,closed_by FROM defects WHERE build=? ORDER BY id",(build,))
    open_blockers=[d["id"] for d in defects if d["severity"]=="blocking" and d["closed_by"] is None]
    reasons=[]
    if not cases: reasons.append("NO_CASES")
    if any(c["status"]!="PASS" for c in cases): reasons.append("INCOMPLETE_OR_FAILED")
    if open_blockers: reasons.append("OPEN_BLOCKERS")
    return {"build":dict(item),"cases":cases,"defects":defects,"open_blockers":open_blockers,"ready":not reasons,"reasons":reasons}

def perform(db,a):
    action=a.action
    if action=="build":
        db.execute("INSERT INTO builds(id,artifact) VALUES (?,?)",(nonempty(a.build),nonempty(a.artifact)))
        return {"created":a.build}
    if action=="report":
        return report(db,a.build)
    mutable(db,a.build)
    if action=="case":
        db.execute("INSERT INTO cases VALUES(?,?,?)",(a.build,nonempty(a.name),nonempty(a.expected)))
    elif action=="run":
        seq=db.execute("INSERT INTO executions(build,name,observed,note) VALUES(?,?,?,?)",
                       (a.build,a.name,nonempty(a.observed),nonempty(a.note))).lastrowid
        # A later failed regression reopens a closed defect in the same case.
        expected=db.execute("SELECT expected FROM cases WHERE build=? AND name=?",(a.build,a.name)).fetchone()[0]
        if a.observed != expected:
            db.execute("""UPDATE defects SET raised_after=?,closed_by=NULL
                          WHERE build=? AND name=? AND closed_by IS NOT NULL""",(seq,a.build,a.name))
        return {"seq":seq,"status":"PASS" if a.observed==expected else "FAIL"}
    elif action=="defect":
        seq=db.execute("SELECT COALESCE(MAX(seq),0) FROM executions WHERE build=?",(a.build,)).fetchone()[0]
        db.execute("INSERT INTO defects VALUES(?,?,?,?,?,?,NULL)",
                   (a.build,nonempty(a.id),a.name,a.severity,nonempty(a.steps),seq))
    elif action=="close":
        d=db.execute("SELECT * FROM defects WHERE build=? AND id=?",(a.build,a.id)).fetchone()
        if not d or d["closed_by"] is not None:
            raise ValueError("unknown or already closed defect")
        test=db.execute("""SELECT e.seq,e.observed,c.expected FROM executions e JOIN cases c
            ON c.build=e.build AND c.name=e.name WHERE e.build=? AND e.name=?
            ORDER BY e.seq DESC LIMIT 1""",(a.build,d["name"])).fetchone()
        if not test or test["seq"]!=a.seq or test["seq"]<=d["raised_after"] or test["observed"]!=test["expected"]:
            raise ValueError("latest passing regression after defect required")
        db.execute("UPDATE defects SET closed_by=? WHERE build=? AND id=?",(a.seq,a.build,a.id))
    elif action=="approve":
        result=report(db,a.build)
        if not result["ready"]:
            raise ValueError("gate blocked: "+",".join(result["reasons"]))
        db.execute("UPDATE builds SET approved=1 WHERE id=?",(a.build,))
    return {"ok":True,"action":action}

def parser():
    p=argparse.ArgumentParser()
    p.add_argument("--db",required=True)
    subs=p.add_subparsers(dest="action",required=True)
    for action,fields in {
        "build":["build","artifact"], "case":["build","name","expected"],
        "run":["build","name","observed","note"],
        "defect":["build","id","name","severity","steps"],
        "close":["build","id","seq"],"report":["build"],"approve":["build"]
    }.items():
        s=subs.add_parser(action)
        for field in fields:
            kw={"type":int} if field=="seq" else {"choices":["blocking","minor"]} if field=="severity" else {}
            s.add_argument(field,**kw)
    return p

def main():
    a=parser().parse_args()
    db=sqlite3.connect(a.db, timeout=5,isolation_level=None)
    db.row_factory=sqlite3.Row
    try:
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        result=perform(db,a)
        db.commit()
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except (ValueError,sqlite3.Error) as e:
        db.rollback()
        print(str(e),file=sys.stderr)
        return 2
    finally:
        db.close()

if __name__=="__main__":
    sys.exit(main())
