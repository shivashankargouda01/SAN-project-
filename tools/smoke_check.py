from fastapi.testclient import TestClient
from stscache import api

def check(paths):
    c = TestClient(api.app)
    for p in paths:
        try:
            r = c.get(p)
            print(p, r.status_code)
            txt = r.text[:400].replace('\n','\\n')
            print(txt)
        except Exception as e:
            print(p, 'EXCEPTION', e)

if __name__ == '__main__':
    paths = ['/', '/landing', '/signup_page', '/login_page', '/dashboard_page', '/status']
    check(paths)
