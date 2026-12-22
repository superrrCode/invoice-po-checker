from engine import CRM
crm=CRM()
for r in [
dict(company='ExampleCloud',domain='examplecloud.example',industry='saas',employees=60,evidence='Hiring customer support engineers (synthetic signal)',source='https://examplecloud.example/jobs'),
dict(company='Example Retail',domain='exampleretail.example',industry='retail',employees=120,evidence='Launching new inventory workflow (synthetic signal)',source='https://exampleretail.example/news'),
dict(company='Example Heavy Industry',domain='heavy.example',industry='other',employees=1400,evidence='Annual report published (synthetic signal)',source='https://heavy.example/news'),
dict(company='Example Suppressed',domain='suppressed.example',industry='software',employees=20,evidence='Hiring support staff (synthetic signal)',source='https://suppressed.example/jobs',opt_out=True)
]: crm.upsert(r)
print('Four fictional companies imported. No real data or messages.')
