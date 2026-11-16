import urllib.request,re,json
base='http://127.0.0.1:18766'
page=urllib.request.urlopen(base).read().decode()
token=re.search(r"const TOKEN='([^']+)'",page).group(1)
r=json.load(urllib.request.urlopen(urllib.request.Request(base+'/api/daily-latest',headers={'X-Mission-Token':token})))
assert 'Daily Change Briefing' in r['text']
print('Latest briefing endpoint verified:',len(r['text']),'characters')
