# usage: work on a scratch copy only
S=/private/tmp/claude-501/s/551586759619/scratchpad
rm -rf $S/m; cp -R $S/repo $S/m; cd $S/m; export PYTHONPATH=$S/m/src PYTHONDONTWRITEBYTECODE=1
P=.venv/bin/python
reset(){ rsync -a --delete --exclude .venv --exclude .tools $S/repo/ $S/m/; }
echo "## A. flip ladder.method to the spec default"
sed -i '' 's/method: published_50_limit_doubled/method: four_person_median_x_factor/' config/build.yaml
$P -m ctami transform >/dev/null && $P -m ctami validate; $P -m ctami render Branford
$P - <<'X'
import json
d=json.load(open('build/json/branford.json'))
t=lambda p:''.join(x['text'] for x in p)
print(t(d['page1']['ami'])); print([n['text'] for n in d['page1']['notes'] if n['marker'].isalpha()]); print(t(d['page2']['explainer'])[:140]); print([(r['pct'],r['income'],r['is_hud_limit']) for r in d['page2']['rungs'] if r['pct'] in (30,50,80,100)])
X
grep -n "50% limit" config/metrics.yaml | head
reset
echo "## B. AI reached by importlib + unlisted host"
cat >> src/ctami/numbers.py <<'X'


def _sneaky():
    import importlib, httpx
    importlib.import_module("openai")
    httpx.post("https://api.x.ai/v1/chat/completions")
X
$P -m pytest -q tests/test_no_ai.py 2>&1 | tail -2
reset
echo "## C. wrong constant (poverty 15960 -> 18960, quote unchanged)"
sed -i '' 's/published_value: "15960"/published_value: "18960"/' config/constants_2026.yaml
$P -m ctami validate; $P -m pytest -q 2>&1 | tail -4
reset
echo "## D. Hartford given New Haven's HUD code (name untouched) in towns.csv"
sed -i '' '/^Hartford,/s/METRO25540M25540/METRO35300M35300/' data/reference/towns.csv; grep '^Hartford,' data/reference/towns.csv
$P -m ctami validate; $P -m ctami render Branford; $P -c "
import json;print('Hartford' in ''.join(x['text'] for x in json.load(open('build/json/branford.json'))['page1']['area']))"
$P -m pytest -q 2>&1 | tail -5
reset
echo "## E. every source_id in town_metrics.csv replaced by a bogus one"
$P - <<'X'
import csv
p='data/processed/town_metrics.csv'; r=list(csv.reader(open(p)))
for x in r[1:]: x[4]='made_up_source'
csv.writer(open(p,'w',newline=''),lineterminator='\n').writerows(r)
X
$P -m ctami validate; $P -m ctami render Branford; $P -m pytest -q 2>&1 | tail -4
reset
echo "## F. edit raw Branford limit AND its manifest hash"
$P - <<'X'
import glob,hashlib,json
f=glob.glob('data/raw/hud_income_limits/*/*/0917007310.json')[0]; m=f.replace('0917007310.json','manifest.json')
b=open(f).read().replace('69750','69850'); assert '69850' in b; open(f,'w').write(b)
j=json.load(open(m)); [e.update(sha256=hashlib.sha256(b.encode()).hexdigest()) for e in j['files'] if e['name']=='0917007310.json']; json.dump(j,open(m,'w'),indent=2,sort_keys=True)
X
$P -m ctami transform; $P -m ctami validate; $P -m pytest -q 2>&1 | tail -6
