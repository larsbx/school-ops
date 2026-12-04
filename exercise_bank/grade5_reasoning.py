"""Private review drafts for Grade 5 evidence lineages and diagnostic trees."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
from contextlib import closing
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from .core import Sampler, canonical, seal

VERSION = 'grade5-reasoning-1'
DB = 'reasoning-exposures.sqlite3'
YES, NO, UNKNOWN = 'yes', 'no', '?'


def shuffled(rng, values):
    pool = list(values)
    return [pool.pop(rng.integer(0, len(pool)-1)) for _ in range(len(pool))]


def generate(seed):
    if not isinstance(seed, str) or not re.fullmatch('[0-9a-f]{32}', seed):
        raise ValueError('invalid private seed')
    r = Sampler('grade5-reasoning', seed, version=VERSION)
    labels = shuffled(r, ['Kite', 'Lamp', 'Shell', 'Drum', 'Bell', 'Leaf', 'Key', 'Star'])[:4]
    tests = shuffled(r, ['Ring', 'Bar', 'Notch', 'Loop', 'Cross', 'Edge', 'Hole', 'Tab'])[:4]
    bits = shuffled(r, list(product((0, 1), repeat=2)))
    isolated = r.integer(0, 3)
    flips = [r.integer(0, 1) for _ in range(4)]
    rows = {}
    for i, (a, b) in enumerate(bits):
        values = [a, b, a ^ b, int(i == isolated)]
        rows[labels[i]] = {t: (YES if v ^ f else NO)
                           for t, v, f in zip(tests, values, flips, strict=True)}
    primary, secondary, extra, rare = tests
    # The balanced branch NOT containing the singleton is the longer branch.
    missing = NO if rows[labels[isolated]][primary] == YES else YES
    rare_value = rows[labels[isolated]][rare]
    common = NO if rare_value == YES else YES
    pair = [c for c in labels if rows[c][primary] == missing]
    ids = shuffled(r, [f'R{i}' for i in range(1, 7)])
    a, b, c, d, e, f = ids
    locations = shuffled(r, ['shelf', 'drawer', 'basket', 'cabinet', 'bench', 'rack'])[:2]
    # Two distinct observers; one three-document lineage with a branched or chained copy.
    records = [dict(id=a, kind='observation', place=locations[0]),
               dict(id=b, kind='copy', parent=a),
               dict(id=c, kind='copy', parent=b),
               dict(id=d, kind='copy', parent=[a, b, c][r.integer(0, 2)]),
               dict(id=e, kind='observation', place=locations[1]),
               dict(id=f, kind='claim', parents=[a, b, c, d], place=locations[0])]
    return dict(rows=rows, labels=labels, tests=tests, primary=primary,
                secondary=secondary, rare=rare, rare_value=rare_value,
                missing=missing, common=common, pair=pair,
                records=records, record_order=shuffled(r, ids), trace=d,
                locations=locations, context=shuffled(r, ['parcel', 'folder', 'box', 'envelope'])[0])


def lineage(form, record):
    records = {r['id']: r for r in form['records']}
    path = []
    while record not in path:
        path.append(record)
        row = records[record]
        if row['kind'] == 'observation':
            return path
        if row['kind'] != 'copy':
            raise ValueError('claim is not an observation')
        record = row['parent']
    raise ValueError('cycle in lineage')


def compatible(form, observations):
    """Unknown imposes no constraint; repeated contradictory readings stay distinct."""
    if any(t not in form['tests'] or v not in (YES, NO, UNKNOWN) for t,v in observations):
        raise ValueError('invalid test result')
    return [c for c in form['labels'] if all(v == UNKNOWN or form['rows'][c][t] == v
                                            for t,v in observations)]


def partition(form, candidates, test):
    return {v: [c for c in candidates if form['rows'][c][test] == v] for v in (YES, NO)}


def optimal_depth(form):
    @lru_cache(None)
    def solve(candidates, remaining):
        if len(candidates) <= 1:
            return 0
        depths = []
        for t in remaining:
            parts = partition(form, candidates, t)
            if all(parts.values()):
                depths.append(1 + max(solve(tuple(p), tuple(x for x in remaining if x != t))
                                      for p in parts.values()))
        return min(depths, default=float('inf'))
    return solve(tuple(form['labels']), tuple(form['tests']))


def build_tree(form, order, candidates=None):
    candidates = form['labels'] if candidates is None else candidates
    if len(candidates) == 1:
        return {'leaf': candidates[0]}
    for i, t in enumerate(order):
        parts = partition(form, candidates, t)
        if all(parts.values()):
            return {'test': t, **{v: build_tree(form, order[i+1:], p) for v,p in parts.items()}}
    raise ValueError('order fails to distinguish candidates')


def tree_counts(form, tree, first=None):
    """Check entire tree, not just leaf labels; no empty, repeated or omitted branches."""
    counts = {}
    def visit(node, candidates, used):
        if not isinstance(node, dict):
            raise ValueError('invalid node')
        if set(node) == {'leaf'}:
            if candidates != [node['leaf']]:
                raise ValueError('leaf not uniquely justified')
            counts[node['leaf']] = len(used)
            return
        if set(node) != {'test', YES, NO} or len(candidates) <= 1:
            raise ValueError('invalid branch')
        t = node['test']
        if t not in form['tests'] or t in used:
            raise ValueError('invalid or repeated test')
        if not used and first is not None and t != first:
            raise ValueError('wrong starting test')
        for v, p in partition(form, candidates, t).items():
            if not p:
                raise ValueError('empty branch')
            visit(node[v], p, used + [t])
    visit(tree, form['labels'], [])
    return counts


def oracle(f):
    a,b,s = f['primary'], f['secondary'], f['rare']
    v,w,u = f['missing'], f['common'], f['rare_value']
    records = f['records']
    origins = {p: [r['id'] for r in records if r['kind']=='observation' and r['place']==p]
               for p in f['locations']}
    fast = build_tree(f, [a,b]); slow = build_tree(f, [s,a,b])
    fc, sc = tree_counts(f, fast), tree_counts(f, slow)
    pair = compatible(f, [(a,v),(b,UNKNOWN),(s,w)])
    if len(pair) != 2 or pair != f['pair']:
        raise ValueError('ambiguous missing-result task')
    resolution = compatible(f, [(a,v),(b,YES),(s,w)])
    conflict = compatible(f, [(a,v),(s,u)])
    distinguishing = [t for t in f['tests'] if f['rows'][pair[0]][t]!=f['rows'][pair[1]][t]]
    lower = (len(f['labels'])-1).bit_length()
    depth = optimal_depth(f)
    if (len(resolution) != 1 or conflict or depth != lower or sorted(fc.values()) != [2]*4
            or sorted(sc.values()) != [1,2,3,3] or len(distinguishing) != 2):
        raise ValueError('unexpected difficulty profile')
    return dict(trace=lineage(f,f['trace']), origins=origins, origin_counts={p:len(ids) for p,ids in origins.items()},
                claim_is_observation=False, fast_tree=fast, slow_tree=slow,
                groups=partition(f,f['labels'],a), missing=pair, resolved=resolution,
                conflict=conflict, fast_counts=fc, slow_counts=sc, lower=lower,
                fast_worst=max(fc.values()), slow_worst=max(sc.values()),
                better='J', long_cards=[c for c in f['labels'] if sc[c]==max(sc.values())],
                counterexample=pair[1], distinguishing=distinguishing)


# Every component requires an explicit review state; objective components additionally
# require the exact checked response. Human judgments are NOT inferred by the generator.
RUBRIC = {
    'P1': ('trace','origins','origin_counts','claim_is_observation','conflict_preserved','two_histories','current_check_limit'),
    'P2': ('groups','tree','tree_reason','missing','resolved','conflict','stop_reason'),
    'P3': ('fast_counts','slow_counts','fast_worst','slow_worst','better','long_cards','lower','binary_bound_reason','frequency_limit'),
    'P4': ('counterexample','distinguishing','unresolved','argument_reason','bounded_report'),
}
HUMAN = {'tree_reason','conflict_preserved','two_histories','current_check_limit','stop_reason',
         'binary_bound_reason','frequency_limit','argument_reason','bounded_report'}


def exact_equal(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(exact_equal(actual[k], v) for k,v in expected.items())
    if isinstance(expected, list):
        return len(actual)==len(expected) and all(exact_equal(a,b) for a,b in zip(actual,expected))
    return actual == expected


def exact_set(actual, expected):
    return (isinstance(actual, list) and all(isinstance(x,str) for x in actual)
            and len(actual)==len(expected) and set(actual)==set(expected))


def component_matches(f, key, component, value):
    if component == 'tree':
        try:
            counts = tree_counts(f,value,first=f['primary'])
            return max(counts.values()) == key['lower']
        except (ValueError, TypeError, KeyError):
            return False
    if component == 'unresolved':
        return exact_set(value,key['missing'])
    expected = key[component]
    if component in {'missing','resolved','conflict','long_cards','distinguishing'}:
        return exact_set(value,expected)
    if component in {'groups','origins'}:
        return (isinstance(value,dict) and value.keys()==expected.keys()
                and all(exact_set(value[k],v) for k,v in expected.items()))
    return exact_equal(value,expected)


def review(f, responses, judgments):
    """Private reviewer aid, not learner grading or an approval record."""
    key = oracle(f)
    return {outcome: {c: ('not assessed' if c not in judgments or
                         (c not in HUMAN and c not in responses) else
                         'demonstrated' if judgments[c]=='demonstrated' and
                         (c in HUMAN or component_matches(f,key,c,responses[c])) else
                         'not yet demonstrated') for c in components}
            for outcome,components in RUBRIC.items()}


def outcome_passes(reviewed):
    return {p: set(reviewed.get(p, {})) == set(cs) and
            all(reviewed[p][c]=='demonstrated' for c in cs) for p,cs in RUBRIC.items()}


def render_learner(f, linear=False):
    a,b,s = f['primary'],f['secondary'],f['rare']
    v,w,u = f['missing'],f['common'],f['rare_value']
    rmap = {r['id']: r for r in f['records']}
    lines = ['# Grade 5 reasoning — private review draft', '',
             'Independent review required. These are fictional records. Work without a worked solution. ',
             'Read or hear every named entry. Use labeled cards, a blank branch list, large print, speech, sign, typing, AAC or exact scribing. No speed or handwriting criterion.', '',
             '## 1. Follow the records', '', f'Two people checked the location of a {f["context"]} at different times.']
    for rid in f['record_order']:
        r = rmap[rid]
        if r['kind']=='observation':
            desc=f'Person directly checked and reported {r["place"]}.'
        elif r['kind']=='copy':
            desc=f'Copies {r["parent"]}; no separate check.'
        else:
            desc=f'Claims {r["place"]} is certain because {", ".join(r["parents"])} agree; no separate check.'
        lines.append(f'- {rid}: {desc}')
    lines += ['', f'Trace {f["trace"]} through every copy to the original. Name and count independent observations for each location. Is the certainty claim an additional observation? Explain the disagreement, give two possible histories, and propose a current check. What would that check not settle about the past?', '',
              '## 2. Test the sealed card', '', 'Exactly one of these four cards is sealed. Each listed test costs one token and returns the shown yes or no when correctly performed. A question mark means unavailable, not no.']
    if not linear:
        lines += ['| Card | '+' | '.join(f['tests'])+' |','| --- | '+' | '.join(['---']*4)+' |']
    for c in f['labels']:
        row=f['rows'][c]
        lines.append(f'- {c}: '+ '; '.join(f'{t}: {row[t]}' for t in f['tests'])+'.' if linear else
                     '| '+c+' | '+' | '.join(row[t] for t in f['tests'])+' |')
    lines += ['', f'List both groups after {a}. Construct a tree starting with {a} that identifies every card in at most two tests. Show every yes/no branch and leaf. Explain why no card is lost.', '',
              f'{a} is {v}, {b} is ?, and {s} is {w}. List all possible cards. If {b} becomes yes, what remains? Instead, if {a} is {v} and {s} is {u}, list the possible cards and explain what to do.', '',
              '## 3. Compare plans', '',
              f'Plan J asks {a}, then {b}. Plan K asks {s}; if {u}, stop. Otherwise ask {a}; stop if only one remains, or ask {b}. List both plans’ counts for every card, their largest counts, the better plan for worst case, and every card on a longest K path. Explain why one binary test cannot always identify four cards and whether the better worst-case plan is necessarily better on average without frequencies.', '',
              '## 4. Compare claims', '',
              f'Only {f["pair"][0]} and {f["pair"][1]} remain. A person says {a} = {v} proves {f["pair"][0]}. Another person says both remain possible. Which argument follows from the table? Give a counterexample to the first claim and list every test that separates them. If all separating tests are unavailable, list the remaining cards and write or tell a bounded conclusion that another learner can check.', '']
    return '\n'.join(lines)


def render_teacher(f):
    k=oracle(f)
    lines=['# Grade 5 reasoning — private teacher key', '', 'Draft; no teaching approval. Accept equivalent logical paths and exact scribing; no compensation across components.', '', '## Exact key']
    for name,val in k.items():
        lines.append(f'- {name}: {json.dumps(val,ensure_ascii=False)}')
    lines += [f'- unresolved: {", ".join(k["missing"])}', '', '## Reasoning criteria (human review)',
              '- conflict_preserved: copies add no observation; two separate reports differ, not a vote.',
              '- two_histories: location changed between checks; or observer/record error. Both possible, neither established. Accept other compatible histories.',
              '- current_check_limit: propose a separate check of current location; cannot decide which earlier history occurred.',
              '- tree_reason: every listed card follows its recorded outcomes to exactly one leaf, with neither omitted nor invented candidates.',
              '- stop_reason: unavailable result is no restriction; empty set means stop and recheck model/test/record, no guess.',
              '- binary_bound_reason: at most two outcomes from one binary test, fewer than four cards; two tests suffice by the shown tree.',
              '- frequency_limit: no average guarantee; if the singleton always occurs, K uses one and J two.',
              '- argument_reason: both candidates share the cited result; separating tests give different results.',
              '- bounded_report: retain both if separating tests unavailable, state model assumptions and no certain identification.',
              '- tree: accept alternate valid second tests; require every path to a unique correct leaf, no empty or repeated branches, starting at the named test, and maximum two. The model tree is one answer.', '', '## Noncompensatory rubric']
    for p,cs in RUBRIC.items():
        lines.append(f'- {p}: '+', '.join(cs)+'. All required; omitted/incorrect is not success.')
    lines += ['', 'Independent reviewer checks the exact form, key, prior exposure, entry/rechecks, language load, accessibility and criteria. No learner records here. No course or assessment ID assigned.', '']
    return '\n'.join(lines)


def fingerprints(f):
    # Reserve each concrete packet, not merely the complete form. Presentation
    # order is irrelevant. This does not promise novelty under semantic relabeling.
    evidence = dict(context=f['context'], records=sorted(f['records'],key=lambda r:r['id']))
    diagnostic = dict(rows=f['rows'])
    return sorted(hashlib.sha256(canonical([VERSION, kind, facts]).encode()).hexdigest()
                  for kind,facts in [('lineage',evidence),('diagnostic',diagnostic)])


def bundle(seed):
    f=generate(seed)
    return {'learner.md':render_learner(f), 'learner-linear.md':render_learner(f,True),
            'teacher.md':render_teacher(f),
            'session.json':canonical(seal(dict(version=VERSION,seed=seed,form=f)))}


def require_private(path, directory=False):
    info=path.lstat()
    if not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise ValueError('owner-only regular files and directory required')


def session_path(root,name):
    require_private(root,True)
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,63}',name):
        raise ValueError('invalid local session name')
    # Avoid accidentally placing keys under a checkout (including git worktrees).
    if any((p/'.git').exists() for p in (root.resolve(),*root.resolve().parents)):
        raise ValueError('private root must be outside a repository')
    return root/name


def write_private(path, content):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as file:
        file.write(content.encode())


def new_session(root,name):
    target=session_path(root,name)
    path=root/DB
    if not os.path.lexists(path) and any(root.iterdir()):
        raise ValueError('registry missing in nonempty private root')
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        require_private(path)
    else:
        os.close(fd)
    with closing(sqlite3.connect(path,timeout=10)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='exposures'").fetchone():
            if any(p.name not in (DB, DB+'-journal') for p in root.iterdir()):
                raise ValueError('registry incomplete')
            db.execute('CREATE TABLE exposures (fingerprint TEXT PRIMARY KEY, session TEXT NOT NULL)')
        if os.path.lexists(target) or db.execute('SELECT 1 FROM exposures WHERE session=?',(name,)).fetchone():
            raise ValueError('use a new session name')
        for _ in range(256):
            seed=secrets.token_hex(16)
            digests=fingerprints(generate(seed))
            if not db.execute('SELECT 1 FROM exposures WHERE fingerprint IN (?,?)',digests).fetchone():
                files=bundle(seed)
                db.executemany('INSERT INTO exposures VALUES (?,?)',((d,name) for d in digests))
                break
        else:
            raise ValueError('no fresh concrete form found')
    # Reservation remains if writing fails.
    with TemporaryDirectory(prefix='.reasoning-',dir=root) as pending:
        staging=Path(pending)/'draft'
        staging.mkdir(mode=0o700)
        for filename,content in files.items():
            write_private(staging/filename,content)
        if os.path.lexists(target):
            raise ValueError('use a new session name')
        staging.rename(target)
    return target


def resume_session(root,name):
    target=session_path(root,name)
    require_private(target,True)
    def read(filename):
        path=target/filename
        require_private(path)
        return path.read_bytes()
    manifest=json.loads(read('session.json'))
    if not isinstance(manifest,dict) or manifest.get('version')!=VERSION:
        raise ValueError('invalid private manifest')
    seed=manifest.get('seed')
    files=bundle(seed)
    if any(read(n)!=v.encode() for n,v in files.items()):
        raise ValueError('saved files differ from exact replay')
    require_private(root/DB)
    with closing(sqlite3.connect((root/DB).absolute().as_uri()+'?mode=ro',uri=True)) as db:
        if sorted(d for (d,) in db.execute('SELECT fingerprint FROM exposures WHERE session=?',(name,))) != fingerprints(generate(seed)):
            raise ValueError('registry differs from replay')
    return target


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('new','resume'))
    parser.add_argument('private_root',type=Path)
    parser.add_argument('name')
    args=parser.parse_args(argv)
    try:
        (new_session if args.command=='new' else resume_session)(args.private_root,args.name)
    except (OSError, ValueError, sqlite3.Error, TypeError, KeyError):
        parser.exit(2,'Private draft operation refused. Check root, session and registry.\n')
    print('Private draft saved or replay verified. Review locally; do not publish.')


if __name__=='__main__':
    main()
