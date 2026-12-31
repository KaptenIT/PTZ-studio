"""List LED-related names and values only. No writes."""
import getpass,re,sys
from control import address
from iriz import Axis
host=address(sys.argv[1] if len(sys.argv)>1 else '192.168.2.111')
cam=Axis('http://'+host,input('Axis-användare: '),getpass.getpass('Lösenord: '),None)
def read():
    result={}
    for line in cam.call('/axis-cgi/param.cgi?action=list').splitlines():
        key,_,value=line.partition('=')
        if re.search(r'tally|(?:^|\.)(?:status)?led|indicator|lightcontrol',key,re.I) and not re.search('password|secret|token',key,re.I):
            result[key]=value[:80]
    return result
a=read()
print(a or 'Inga kända LED-parametrar hittades.')
input('Ändra endast tally-inställningen i Axis webbgränssnitt, spara och tryck Enter: ')
b=read()
for k in sorted(a.keys()|b.keys()):
    if a.get(k)!=b.get(k): print(k,a.get(k),'->',b.get(k))
print('Återställ inställningen i kameran.')
