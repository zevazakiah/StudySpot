"""Optional Chromium smoke test. pip install playwright; playwright install chromium."""
import tempfile, os, json, shutil
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from app.main import app
from urllib.parse import urlsplit

with tempfile.TemporaryDirectory() as tmp:
    os.environ['STUDYSPOT_DB']=str(Path(tmp)/'browser.sqlite3')
    with TestClient(app) as client, sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=shutil.which('chromium') or None)
        for width,height in [(375,812),(1280,900)]:
            page=browser.new_page(viewport={'width':width,'height':height},service_workers='block')
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            def respond(route):
                req=route.request
                u=urlsplit(req.url)
                if u.hostname=='maps.google.com':
                    route.fulfill(status=200,content_type='text/html',body='<html><body>Map preview test fixture</body></html>')
                    return
                if u.hostname!='studyspot.test':
                    route.abort()
                    return
                target=u.path+('?' + u.query if u.query else '')
                kw={}
                if req.post_data: kw['content']=req.post_data;kw['headers']={'Content-Type':'application/json'}
                resp=client.request(req.method,target,**kw)
                route.fulfill(status=resp.status_code,body=resp.content,content_type=resp.headers.get('content-type','application/octet-stream'))
            page.route('**/*',respond)
            page.goto('http://studyspot.test/')
            page.wait_for_selector('.place-card')
            assert page.locator('.place-card').count()==60
            assert page.locator('.hero-art').is_visible()
            assert page.locator('.hero-art use').get_attribute('href')=='#art-desk'
            assert page.locator('.place-photo[aria-hidden=true]').count()==60
            page.locator('#search').fill('WARJON')
            page.wait_for_selector('.venue-thumbnail')
            assert page.locator('.venue-thumbnail').evaluate("(img)=>img.complete && img.naturalWidth>0") or page.locator('.venue-thumbnail').evaluate("(img)=>img.decode().then(()=>img.naturalWidth>0)")
            page.locator('.place-card').first.click()
            assert 'StudySpot research team' in page.locator('.venue-photo figcaption').inner_text()
            assert page.locator('.photo-source-link').count()==2
            assert page.locator('.photo-source-link').first.get_attribute('href')=='https://restaurantguru.com/WARJON-Kemanggisan-West-Jakarta'
            assert 'Source: group research sheet' not in page.locator('#detail-content').inner_text()
            assert 'Recheck before visiting.' not in page.locator('#detail-content').inner_text()
            assert page.locator('.venue-cover').evaluate("(img)=>img.decode().then(()=>img.naturalWidth>0)")
            page.locator('#close').click()
            page.locator('#search').fill('Library BINUS')
            page.locator('.venue-thumbnail').wait_for()
            page.locator('.place-card').first.click()
            assert 'Not the library interior' in page.locator('.venue-photo figcaption').inner_text()
            assert page.locator('.venue-photo figcaption a').count()==2
            assert page.locator('.photo-source-link').first.get_attribute('href')=='https://support.binus.ac.id/760-1311367'
            page.locator('#close').click()
            page.locator('#search').fill('')
            assert page.locator('.place-card').count()==60
            assert page.evaluate("[...document.querySelectorAll('.art use')].every(el=>document.querySelector(el.getAttribute('href')) instanceof SVGSymbolElement)")
            page.locator('#saved-toggle').click()
            assert page.locator('.empty-art use').get_attribute('href')=='#art-saved'
            page.locator('#saved-toggle').click()
            assert page.locator('.place-card').count()==60
            assert page.locator('form#preferences').count()==1
            assert page.locator('#preferences #search').count()==1
            assert page.locator('#preferences #area').count()==1
            page.evaluate("document.getElementById('more-filters').open=true")
            page.locator('#search').fill('Titik Koma')
            page.locator('#budget').fill('30000')
            page.locator('#preferences button[type=submit]').click()
            page.wait_for_selector('.score')
            assert page.locator('.place-card').count()==2
            page.locator('#map-view').click()
            assert page.locator('#map-panel').is_visible()
            assert not page.locator('#places').is_visible()
            assert page.locator('#map-place option').count()==2
            assert 'Titik' in page.locator('#map-name').inner_text()
            assert page.locator('#map-frame').get_attribute('src').startswith('https://maps.google.com/maps?')
            first=page.locator('#map-frame').get_attribute('src')
            page.locator('#map-place').select_option(index=1)
            assert page.locator('#map-frame').get_attribute('src')!=first
            assert page.locator('#map-external').get_attribute('href').startswith('https://www.google.com/maps')
            page.locator('#map-details').click()
            page.wait_for_selector('.details')
            assert page.locator('.reason-list').count()==0
            assert 'Why this recommendation?' not in page.locator('#detail-content').inner_text()
            page.locator('#close').click()
            page.locator('#list-view').click()
            assert page.locator('.place-card').first.is_visible()
            page.locator('#theme').click()
            assert page.locator('html').get_attribute('data-theme')=='dark'
            page.locator('#browse').click()
            assert page.locator('#search').input_value()==''
            assert page.locator('#area').input_value()==''
            assert page.locator('.place-card').count()==60
            assert page.locator('.score').count()==0
            page.locator('#search').fill('nonexistent-venue-xyz')
            page.locator('#preferences button[type=submit]').click()
            page.wait_for_selector('.empty')
            assert page.locator('.empty-art use').get_attribute('href')=='#art-search'
            page.locator('#map-view').click()
            assert page.locator('#map-empty').is_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            assert not errors,errors
            print(f'{width}px: passed single filter form, search/ranking, map selection (external iframe stubbed), place details, hidden reasons, theme, reset, illustrated empty states, overflow, no JS errors')
            page.close()
        browser.close()
