import urllib.request,re,json
BASE='https://msi.tail97c0ac.ts.net:8443'
page=urllib.request.urlopen(BASE,timeout=15).read().decode()
token=re.search(r"const TOKEN='([^']+)'",page).group(1)
req=urllib.request.Request(BASE+'/api/state',headers={'X-Mission-Token':token,'Origin':BASE})
state=json.load(urllib.request.urlopen(req,timeout=15))
print('HTTPS tailnet authenticated API: OK, projects:',len(state['projects']),'external evidence:',len(state.get('external_evidence',[])))
