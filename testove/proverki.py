"""Общи проверки за видео сайт – работят и със safaridriver (Mac), и с Appium (iPhone симулатор).

Всяка проверка връща (ok: bool | None, бележка: str). None = не се проверява на това устройство.
Селекторите са в config.json, за да може шаблонът да се ползва и за други проекти.
"""
import json
import os
import time

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.actions import interaction
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.pointer_input import PointerInput
from selenium.webdriver.common.by import By

TUK = os.path.dirname(os.path.abspath(__file__))


def zaredi_config():
    pat = os.environ.get("CONFIG", "").strip() or os.path.join(TUK, "..", "config.json")
    with open(pat, encoding="utf-8") as f:
        c = json.load(f)
    baza = os.environ.get("TEST_URL", "").strip() or c.get("baza", "")
    if not baza:
        raise SystemExit("Няма TEST_URL (repository variable) и няма baza в config.json")
    c["baza"] = baza.rstrip("/")
    return c


def snimka(drv, papka, ime):
    if os.environ.get("BEZ_SNIMKI") == "1":  # режим sayt в публично хранилище – без снимки на клиентско съдържание
        return
    os.makedirs(papka, exist_ok=True)
    try:
        drv.save_screenshot(os.path.join(papka, ime + ".png"))
    except Exception:
        pass


def chakai(drv, js, sek=30, stapka=0.25):
    kray = time.time() + sek
    while time.time() < kray:
        try:
            if drv.execute_script(js):
                return True
        except Exception:
            pass
        time.sleep(stapka)
    return False


def zarezhdane(drv, c, pat):
    drv.get(c["baza"] + pat)
    chakai(drv, "return document.readyState === 'complete'", 40)
    time.sleep(1.5)
    if os.environ.get("BEZ_ZAPIS") == "1":  # жив сайт: гледане без записи – POST към сайта и пулсът се спират в страницата
        drv.execute_script(
            "if(!window.__bezZapis){window.__bezZapis=1;const f=window.fetch.bind(window);window.fetch=(u,o)=>{const m=((o&&o.method)||(u&&u.method)||'GET').toUpperCase();"
            "return m==='GET'||m==='HEAD'?f(u,o):Promise.resolve(new Response('{}',{status:200,headers:{'content-type':'application/json'}}));};try{navigator.sendBeacon=()=>true;}catch(e){}}"
        )
    zaglavie = drv.title or ""
    if "cloudflareaccess" in (drv.current_url or "") or "Sign in" in zaglavie:
        return False, "спира на Cloudflare Access (няма/грешен токен)"
    # без заглавие в бележката: хранилището е публично, а заглавията може да са имена на клиенти
    return True, "отворена"


def kartinki(drv, c):
    """Картинките заредени ли са и останали ли са скелети след 6 с (чака до 20 с първите картинки – бавни симулатори)."""
    time.sleep(6)
    t0 = time.time()
    chakai(drv, "return [...document.images].some(i=>{const q=i.getBoundingClientRect();return q.width>20&&q.height>20&&q.top<innerHeight*2&&i.complete&&i.naturalWidth>0;})", 14)
    izch = time.time() - t0
    r = drv.execute_script(
        """
        const imgs=[...document.images].filter(i=>{const q=i.getBoundingClientRect();return q.width>20&&q.height>20&&q.top<innerHeight*2;});
        const sch=imgs.filter(i=>i.complete&&i.naturalWidth===0).length;
        const ok=imgs.filter(i=>i.complete&&i.naturalWidth>0).length;
        const sk=[...document.querySelectorAll(arguments[0])].filter(e=>{const q=e.getBoundingClientRect();return q.width>0&&q.height>0&&q.top<innerHeight;}).length;
        return {vsichki:imgs.length, ok:ok, schupeni:sch, skeleti:sk};
        """,
        c["selektori"]["skelet"],
    )
    dobre = r["vsichki"] > 0 and r["schupeni"] == 0 and r["skeleti"] == 0
    return dobre, f"картинки {r['ok']}/{r['vsichki']}, счупени {r['schupeni']}, скелети {r['skeleti']}" + (f", чакане +{izch:.1f} с" if izch > 0.5 else "")


def pusni(drv, c, sek=30):
    """Натиска „Пусни“ (истински клик = жест на потребителя) и чака видеото да тръгне."""
    t0 = time.time()
    btn = drv.find_elements(By.CSS_SELECTOR, c["selektori"]["pusni"])
    if btn:
        try:
            btn[0].click()
        except Exception:
            drv.execute_script("arguments[0].click()", btn[0])
    # bild2 3981: при отказ (NotAllowedError) плейърът връща бутона „Пусни“ (data-mr-blocked="1") – човек натиска пак;
    # тестът прави същото (до 2 пъти) и записва колко повторни натискания са били нужни
    povt = 0
    kraj = time.time() + sek
    tragna = False
    while time.time() < kraj:
        if drv.execute_script("const v=document.querySelector('video');return !!v&&v.currentTime>0.3"):
            tragna = True
            break
        bl = drv.find_elements(By.CSS_SELECTOR, '[data-mr-blocked="1"]')
        if bl and povt < 2:
            try:
                bl[0].click()
            except Exception:
                drv.execute_script("arguments[0].click()", bl[0])
            povt += 1
        time.sleep(0.5)
    if not tragna:
        # втори опит – беззвучно пускане (политиките за автоматично пускане в Safari)
        drv.execute_script("const v=document.querySelector('video'); if(v){v.muted=true; v.play().catch(()=>{});}")
        tragna = chakai(drv, "const v=document.querySelector('video');return !!v&&v.currentTime>0.3", 10)
    st = drv.execute_script(
        "const v=document.querySelector('video');return v?{src:(v.currentSrc||'').slice(0,8),rs:v.readyState,err:v.error&&v.error.code,h:v.videoHeight}:null"
    )
    bel = f"старт {time.time() - t0:.1f} с, повторни „Пусни“ {povt}, звук вкл. бутон {bool(drv.find_elements(By.CSS_SELECTOR, '[data-mr-unmute]'))}, {st}"
    # bild2 3963: времена на мрежата за плейлистите и сегментите (без домейн) – мрежа или плейър при бавен старт
    try:
        rt = drv.execute_script("try{return performance.getEntriesByType('resource').filter(e=>/\\.(m3u8|ts|m4s|mp4)(\\?|$)/.test(e.name)).slice(0,6).map(e=>[e.name.split('/').pop().split('?')[0].slice(-24),Math.round(e.startTime),Math.round(e.duration),e.transferSize||0])}catch(e){return 'грешка'}")
        bel += f", мрежа={rt}"
        st0 = drv.execute_script("try{const s=(window.__mrDiag||{}).start;return s?JSON.stringify(Object.fromEntries(Object.entries(s).map(([k,v])=>[k,typeof v==='number'?Math.round(v):v]))):null}catch(e){return 'грешка'}")
        bel += f", start={st0}"
        ev = drv.execute_script("try{const d=window.__mrDiag||{};return JSON.stringify({ev:(d.ev||[]).map(x=>[Math.round(x.t),x.e,x.p?1:0,x.rs,x.m?1:0,Math.round((x.ct||0)*10)/10]),ads:window.__mrAds||null}).slice(0,2500)}catch(e){return 'грешка'}")
        bel += f", ev={ev}"
    except Exception as e:
        bel += f", мрежа=недостъпна ({type(e).__name__})"
    if not tragna:
        # диагностика без съдържание от сайта (публично хранилище): само броеве и възможности на браузъра
        d = drv.execute_script(
            """const v=document.createElement('video');
            return {btn:document.querySelectorAll(arguments[0]).length, video:document.querySelectorAll('video').length,
              secure:window.isSecureContext, mse:!!(window.MediaSource||window.ManagedMediaSource),
              hls:v.canPlayType('application/vnd.apple.mpegurl'), h264:v.canPlayType('video/mp4; codecs="avc1.640028"'),
              hevc:v.canPlayType('video/mp4; codecs="hvc1.1.6.L123.B0"'), av1:v.canPlayType('video/mp4; codecs="av01.0.08M.08"')};""",
            c["selektori"]["pusni"],
        )
        d2 = drv.execute_script(
            "return {buttons:document.querySelectorAll('button').length, iframes:document.querySelectorAll('iframe').length,"
            " player:document.querySelectorAll('[class*=player i],[data-player]').length, text:(document.body.innerText||'').length,"
            " ready:document.readyState, proto:location.protocol,"
            " appErr:/Application error|client-side exception/i.test(document.body.innerText||''),"
            " e404:/\\b404\\b|не е намер|not found/i.test(document.body.innerText||''),"
            " e500:/\\b50[0-9] (Internal|Bad Gateway|Service Unavailable|Gateway)|Нещо се обърка|Възникна грешка|Internal Server/i.test(document.body.innerText||''),"
            " access:/cloudflareaccess|Cloudflare Access/i.test(document.body.innerText+location.href)}"
        )
        try:
            md = drv.execute_script("try{return JSON.stringify(window.__mrDiag||null).slice(0,400)}catch(e){return 'грешка'}")
        except Exception as e:
            md = type(e).__name__
        bel += f", диагн. {d}, {d2}, mrDiag={md}"
        try:  # грешки от конзолата на Safari (само на iPhone през Appium); адресите се махат – хранилището е публично
            import re as _re
            logs = [x for x in drv.execute("getLog", {"type": "safariConsole"})["value"] if str(x.get("level", "")).upper() in ("SEVERE", "ERROR")]
            # само пътят на файла (напр. /_next/static/chunks/x.js) – без домейн; ред и колона – за намиране на мястото
            def _kratko(x):
                try:
                    m = json.loads(x.get("message", "{}"))
                except Exception:
                    m = {"text": str(x.get("message", ""))}
                txt = _re.sub(r"(https?:)?//[^\s'\"/]+", "", str(m.get("text", "")))[:110]
                url = _re.sub(r"^(https?:)?//[^/]+", "", str(m.get("url", "")))[:90]
                return f"{txt} @ {url}:{m.get('line')}:{m.get('column')}"
            msg = [_kratko(x) for x in logs[-6:]]
            bel += f", конзола: {msg or 'няма грешки'}"
        except Exception as e:
            bel += f", конзола: недостъпна ({type(e).__name__})"
    if tragna:
        try:
            bel += ", mrDiag=" + str(drv.execute_script("try{return JSON.stringify(window.__mrDiag||null).slice(0,300)}catch(e){return null}"))
        except Exception:
            pass
    return tragna, bel


def prevartane(drv):
    # bild2 13.12: без execute_async_script – на iPhone (Appium/XCUITest) асинхронният скрипт пада с „Alert Text: None“
    # и при hls.js, и при native. Кратки синхронни проверки от Python, времето се мери с часовника на страницата.
    out = []
    for f in (0.5, 0.95):
        t0 = drv.execute_script("const v=document.querySelector('video'); v.currentTime=v.duration*arguments[0]; return performance.now();", f)
        ok = chakai(drv, "const v=document.querySelector('video'); return !v.seeking && v.readyState>=3;", 30, 0.2)
        c, t1 = drv.execute_script("const v=document.querySelector('video'); return [v.currentTime, performance.now()];")
        time.sleep(1.5)
        c2 = drv.execute_script("return document.querySelector('video').currentTime")
        # bild2 3108: страницата сама мери превъртането (__mrDiag.seeks: seekedMs, playingMs) – по-точно от Appium
        sk = drv.execute_script("const s=(window.__mrDiag||{}).seeks; return (s&&s.length)?s[s.length-1]:null;")
        vreme = (f"{sk.get('seekedMs')}/{sk.get('playingMs')} ms" if isinstance(sk, dict) and sk.get("seekedMs") is not None else f"{(t1 - t0) / 1000:.1f}s")
        if ok and c2 > c:
            out.append(f"{round(f*100)}%:{vreme}")
        else:
            # bild2 3683: при СТОИ – пълна диагностика (engine/fallback, seeks[].mode, буфер); домейните се махат – хранилището е публично
            try:
                import re as _re
                dg = drv.execute_script("try{const v=document.querySelector('video');return JSON.stringify({d:window.__mrDiag,rs:v.readyState,p:v.paused,s:v.seeking,ns:v.networkState,ct:v.currentTime,b:[...Array(v.buffered.length)].map((_,i)=>[v.buffered.start(i)|0,v.buffered.end(i)|0]),src:(v.currentSrc||'').slice(0,5)})}catch(e){return 'грешка '+e}")
                dg = _re.sub(r"(https?:)?//[^\s'\"/]+", "", str(dg))[:1500]
            except Exception as e:
                dg = type(e).__name__
            out.append(f"{round(f*100)}%:СТОИ диагн={dg}")
    return all("СТОИ" not in x for x in out), " ".join(out)


def pregled(drv, c):
    """Преглед на кадъра при посочване над лентата (само с мишка – Mac)."""
    bar = drv.find_elements(By.CSS_SELECTOR, c["selektori"]["lenta"])
    if not bar:
        return False, "няма лента за превъртане"
    # Safari (safaridriver) отказва „посочване“ върху скрита/прозрачна лента, затова:
    # 1) посочваме видеото (лентата се показва), 2) местим мишката по координати в прозореца.
    vid = drv.find_elements(By.CSS_SELECTOR, "video")
    drv.execute_script("arguments[0].scrollIntoView({block:'center'})", vid[0] if vid else bar[0])
    time.sleep(0.5)
    if vid:
        ActionChains(drv).move_to_element(vid[0]).pause(0.6).perform()
    r = drv.execute_script(
        "const q=document.querySelector(arguments[0]).getBoundingClientRect();return [q.left,q.top,q.width,q.height];",
        c["selektori"]["lenta"],
    )
    if not r or r[2] < 10:
        return False, "лентата няма размер след посочване на видеото"
    y = int(r[1] + r[3] / 2)
    ab = ActionBuilder(drv)
    ab.pointer_action.move_to_location(int(r[0] + r[2] * 0.3), y)
    ab.pointer_action.pause(0.4)
    ab.pointer_action.move_to_location(int(r[0] + r[2] * 0.6), y)
    ab.pointer_action.pause(1.5)
    ab.perform()
    n = drv.execute_script(
        """
        const bar=document.querySelector(arguments[0]).getBoundingClientRect();
        return [...document.querySelectorAll('img,canvas,video,div')].filter(e=>{const q=e.getBoundingClientRect();const s=getComputedStyle(e);
          return q.bottom<=bar.top+2&&q.bottom>bar.top-220&&q.width>60&&q.width<420&&q.height>30&&s.opacity!=='0'&&s.visibility!=='hidden'&&(e.tagName!=='DIV'||s.backgroundImage!=='none');}).length;
        """,
        c["selektori"]["lenta"],
    )
    return n > 0, f"{n} елемент(а) с кадър над лентата"


def mini_pleyar(drv):
    # Независимо от предната проверка: видеото трябва да върви преди скрола (мини-плейърът излиза само докато върви).
    # bild2 13.12: play() без жест на потребителя е позволен на iPhone само без звук – иначе Safari го отказва и видеото остава
    # на пауза (след предните проверки iOS може да го е спрял). Беззвучно пускане е честно: проверката е за малкия прозорец.
    drv.execute_script("window.scrollTo(0,0); const v=document.querySelector('video'); if(v && v.paused){ v.muted=true; const p=v.play(); if(p&&p.catch) p.catch(()=>{}); }")
    chakai(drv, "const v=document.querySelector('video'); return !!v && !v.paused && v.currentTime > 0;", 15)
    for _ in range(6):
        drv.execute_script("window.scrollBy(0, 300)")
        time.sleep(0.3)
    time.sleep(2.5)
    r = drv.execute_script(
        """const v=document.querySelector('video'); const q=v.getBoundingClientRect();
        return {w:Math.round(q.width),h:Math.round(q.height),l:Math.round(q.left),t:Math.round(q.top),iw:innerWidth,ih:innerHeight,pauza:v.paused};"""
    )
    ok = 50 < r["w"] < r["iw"] * 0.75 and r["t"] > r["ih"] * 0.3 and r["t"] + r["h"] <= r["ih"] + 2 and r["l"] + r["w"] > r["iw"] * 0.55
    drv.execute_script("window.scrollTo(0,0)")
    time.sleep(1)
    return ok, f"{r['w']}x{r['h']} @{r['l']},{r['t']} (екран {r['iw']}x{r['ih']}), {'пауза' if r['pauza'] else 'върви'}"


def pip(drv, c):
    btn = drv.find_elements(By.CSS_SELECTOR, c["selektori"]["pip"])
    podkrepa = drv.execute_script(
        "const v=document.querySelector('video');return {std:!!document.pictureInPictureEnabled, webkit:!!(v&&v.webkitSupportsPresentationMode&&v.webkitSupportsPresentationMode('picture-in-picture'))}"
    )
    if not btn:
        if not (podkrepa.get("std") or podkrepa.get("webkit")):
            # браузърът (напр. iOS симулаторът) не поддържа – правилно е бутонът да липсва
            return None, f"браузърът не поддържа картина в картина – бутонът правилно липсва ({podkrepa})"
        return False, f"няма бутон картина в картина (браузърът поддържа: {podkrepa})"
    try:
        btn[0].click()
    except Exception as e:
        return False, f"бутонът не се натиска: {str(e)[:60]}"
    vleze = chakai(drv, "const v=document.querySelector('video');return !!document.pictureInPictureElement||(v&&v.webkitPresentationMode==='picture-in-picture')", 5)
    drv.execute_script(
        "try{if(document.pictureInPictureElement)document.exitPictureInPicture();const v=document.querySelector('video');if(v&&v.webkitPresentationMode==='picture-in-picture')v.webkitSetPresentationMode('inline');}catch(e){}"
    )
    return vleze, ("влезе в картина в картина" if vleze else "бутон има, но не влезе") + f" (поддръжка {podkrepa})"


def _tap(drv, el, fx, n):
    """n бързи докосвания с истински W3C touch събития върху елемента (относително място fx по ширина)."""
    w = el.size["width"]
    x = int(w * (fx - 0.5))
    ab = ActionBuilder(drv, mouse=PointerInput(interaction.POINTER_TOUCH, "prast"))
    for i in range(n):
        ab.pointer_action.move_to(el, x, 0).pointer_down().pause(0.05).pointer_up()
        if i < n - 1:
            ab.pointer_action.pause(0.12)
    ab.perform()


def dvoen_tap(drv):
    """Двоен тап ±15 с (само сензорни устройства)."""
    v = drv.find_element(By.CSS_SELECTOR, "video")
    # Видеото продължава да върви (на пауза плейърът третира тапа другояче). Превъртането се смята като
    # промяна на currentTime МИНУС изминалото време по часовника на страницата × скоростта – бавните симулатори не пречат.
    drv.execute_script("const v=document.querySelector('video'); v.currentTime=v.duration*0.4; v.play().catch(()=>{});")
    time.sleep(2)
    t = lambda: drv.execute_script("const v=document.querySelector('video');return [v.currentTime, performance.now()/1000, v.paused?0:v.playbackRate]")
    def skok(a, b):
        return round((b[0] - a[0]) - (b[1] - a[1]) * (a[2] or b[2]), 1)
    rez = {}
    try:
        a = t(); _tap(drv, v, 0.85, 2); time.sleep(1); rez["desno"] = skok(a, t())
        a = t(); _tap(drv, v, 0.85, 4); time.sleep(1); rez["desno_4"] = skok(a, t())
        a = t(); _tap(drv, v, 0.15, 2); time.sleep(1); rez["lyavo"] = skok(a, t())
    except Exception as e:
        return None, f"докосванията не се изпълниха в този драйвер: {str(e)[:80]}"
    ok = 12 <= rez["desno"] <= 19 and rez["desno_4"] >= 30 and -19 <= rez["lyavo"] <= -12
    return ok, f"дясно {rez['desno']:+} с, 4 тапа {rez['desno_4']:+} с, ляво {rez['lyavo']:+} с"


def zvuk(drv, sensoren):
    """Плъзгач за звука: на Mac трябва да го има и да сменя силата; на iPhone силата е само за четене –
    плъзгачът трябва да липсва, а бутонът за спиране на звука да работи."""
    r = drv.execute_script(
        """const v=document.querySelector('video'); const t=v.volume; v.volume=0.5; const smenia=Math.abs(v.volume-0.5)<0.01; v.volume=t;
        const pl=document.querySelector('input[type=range][data-mr-vol]');
        const bt=document.querySelector('button[aria-label*="звука"]');
        let ok_pl=null; if(pl&&smenia){ const s=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; s.call(pl,'0.3');
          pl.dispatchEvent(new Event('input',{bubbles:true})); pl.dispatchEvent(new Event('change',{bubbles:true})); ok_pl=Math.abs(v.volume-0.3)<0.06; }
        let ok_bt=null; if(bt){ const m=v.muted; bt.click(); ok_bt=(v.muted!==m); if(v.muted!==m) bt.click(); }
        return {smenia:smenia, plazgach:!!pl, plazgach_raboti:ok_pl, buton:!!bt, buton_raboti:ok_bt};"""
    )
    if r["smenia"]:
        ok = r["plazgach"] and r["plazgach_raboti"] is True
    else:
        # iPhone/iPad: силата е само за четене → без плъзгач; бутонът „спри звука“ трябва да работи
        ok = (not r["plazgach"]) and r["buton"]
    return ok, f"{r}"


def stek(drv, c):
    """Диагностика: зарежда началото, слага „уши“ за грешки и минава към видеото с клиентска навигация,
    за да хване стека на грешката (без домейни – хранилището е публично)."""
    # 1) директно зареждане: куката е вградена от обратното прокси преди кода на сайта
    pre = None
    try:
        drv.get(c["baza"] + c["stranitsi"]["video"])
        chakai(drv, "return document.readyState === 'complete'", 40)
        time.sleep(6)
        pre = drv.execute_script("return window.__gr||null")
    except Exception as e:
        pre = ["грешка при четене: " + type(e).__name__]
    import re as _re0
    if pre:
        pre = [_re0.sub(r"(https?:)?//[^/\s]+", "", g) for g in pre]
        return None, f"директно зареждане, грешки {len(pre)}: " + " || ".join(pre)[:2200]
    # 2) иначе клиентска навигация от началото
    drv.get(c["baza"] + c["stranitsi"].get("nachalo", "/"))
    chakai(drv, "return document.readyState === 'complete'", 40)
    time.sleep(2)
    drv.execute_script(
        """window.__gr=[]; const keep=(k,e)=>{try{window.__gr.push(k+': '+String(e&&e.message||e)+' | '+String(e&&e.stack||'').slice(0,1500));}catch(_){}};
        window.addEventListener('error',ev=>keep('error',ev.error||ev.message));
        window.addEventListener('unhandledrejection',ev=>keep('promise',ev.reason));
        const ce=console.error; console.error=function(...a){a.forEach(x=>{if(x instanceof Error)keep('console',x);}); return ce.apply(this,a);};"""
    )
    nav = drv.execute_script(
        "const p=arguments[0]; if(window.next&&window.next.router&&window.next.router.push){window.next.router.push(p);return 'router';}"
        " const a=document.createElement('a'); a.href=p; document.body.appendChild(a); a.click(); return 'link';",
        c["stranitsi"]["video"],
    )
    time.sleep(15)
    gr = drv.execute_script("return window.__gr||null")
    sast = drv.execute_script(
        "return {path:location.pathname.slice(0,30), video:document.querySelectorAll('video').length,"
        " e500:/Нещо се обърка/.test(document.body.innerText||'')}"
    )
    if gr is None:
        return None, f"навигация {nav}: страницата се презареди – няма стек; след това {sast}"
    import re as _re
    gr = [_re.sub(r"(https?:)?//[^/\s]+", "", g) for g in gr]
    return None, f"навигация {nav}, след това {sast}, грешки {len(gr)}: " + " || ".join(gr)[:1800]


# ───────── Нови проверки (proverka2, 10.12.2026): рийл 9:16, емоджи → SVG (вкл. ▶), „Провери пощата си“ (1780), React #418 ─────────

EMOJI_JS = r"""
const re=/\p{Extended_Pictographic}/u; const out=[];
const sel='button, nav a, header a, header button, label, h1, h2, h3, [role=status], [role=alert], .btn-gold, .btn-ghost, [data-mr-clip-actions] *, [data-mr-full-video]';
for (const el of document.querySelectorAll(sel)) {
  const q=el.getBoundingClientRect(); if (q.width===0||q.height===0) continue;
  if (el.closest('a[href^="/video/"] h3, a[href^="/r/"] p, .whitespace-pre-wrap, [role=dialog][aria-label="Емоджи"]')) continue;
  let t=''; for (const n of el.childNodes) if (n.nodeType===3) t+=n.textContent;   // само собствен текст – без заглавия от потребители
  const m=t.match(/\p{Extended_Pictographic}\uFE0F?/gu);
  if (m) out.push(el.tagName.toLowerCase()+': U+'+m.map(x=>x.codePointAt(0).toString(16).toUpperCase()).join(',U+'));
}
return [...new Set(out)].slice(0,8);
"""


def emoji_interfeys(drv):
    """В интерфейса няма емоджи (включително ▶ U+25B6 – на iPhone излиза като цветно емоджи). Без текст от сайта в бележката."""
    time.sleep(1)
    r = drv.execute_script(EMOJI_JS)
    return len(r) == 0, ("няма" if not r else " | ".join(r))


def riyl_9x16(drv, c):
    """MarbiTon: първият рийл/клип е 9:16, целият кадър е под хедъра, бутоните са в кадъра (SVG), звукът се сменя."""
    drv.get(c["baza"] + c["stranitsi"].get("marbiton", "/marbiton"))
    chakai(drv, "return document.readyState === 'complete'", 40)
    if not chakai(drv, "return !!document.querySelector('[data-mr-clip-box]')", 20):
        return False, "няма клип/рийл в MarbiTon ([data-mr-clip-box])"
    time.sleep(1.5)
    r = drv.execute_script(
        """const b=document.querySelector('[data-mr-clip-box]').getBoundingClientRect();
        const h=document.querySelector('header'); const hb=h?h.getBoundingClientRect().bottom:0;
        const vatre=(el)=>{if(!el)return null;const q=el.getBoundingClientRect();return q.left>=b.left-1&&q.right<=b.right+1&&q.top>=b.top-1&&q.bottom<=b.bottom+1;};
        const a=document.querySelector('[data-mr-clip-actions]'); const bt=a?[...a.querySelectorAll('button, a')]:[];
        const z=document.querySelector('[data-mr-clip-box] button[aria-label*="звука"]');
        return {w:Math.round(b.width),h:Math.round(b.height),r:+(b.width/b.height).toFixed(4),top:Math.round(b.top),bot:Math.round(b.bottom),
          hb:Math.round(hb),ih:innerHeight,iw:innerWidth,n:bt.length,nv:bt.filter(x=>vatre(x)).length,zv:vatre(z),svg:a?a.querySelectorAll('svg').length:0,
          hs:document.documentElement.scrollWidth>innerWidth+1};"""
    )
    ok_r = abs(r["r"] - 9 / 16) < 0.012
    ok_v = r["top"] >= r["hb"] - 2 and r["bot"] <= r["ih"] + 1 and not r["hs"]
    ok_b = r["n"] > 0 and r["nv"] == r["n"] and r["zv"] is True and r["svg"] >= r["n"]
    zv = drv.execute_script(
        "const z=document.querySelector('[data-mr-clip-box] button[aria-label*=\"звука\"]'); if(!z) return null;"
        " const a=z.getAttribute('aria-label'); z.click(); return a;"
    )
    time.sleep(0.6)
    zv2 = drv.execute_script("const z=document.querySelector('[data-mr-clip-box] button[aria-label*=\"звука\"]'); return z?z.getAttribute('aria-label'):null;")
    ok_z = zv is not None and zv2 is not None and zv != zv2
    bel = (f"{r['w']}x{r['h']} (={r['r']}), кадър {r['top']}..{r['bot']} под хедъра до {r['hb']}, екран {r['iw']}x{r['ih']}, "
           f"бутони в кадъра {r['nv']}/{r['n']}, SVG {r['svg']}, звук в кадъра {r['zv']}, звукът се сменя {ok_z}")
    return ok_r and ok_v and ok_b and ok_z, bel


def proveri_poshtata(drv, c):
    """1780: регистрация с измислен адрес @example.com → „Провери пощата си“ (адресът скрит, „Прати пак“ заключен,
    „Смени имейла“ връща формата). Адресът е постоянен: първото пускане създава непотвърден профил, следващите минават по
    пътя „имейлът вече съществува“ – отговорът трябва да е СЪЩИЯТ (одит т.3). Без истински данни; паролата е случайна, не се печата."""
    import secrets as _s
    imeyl = c.get("test_imeyl", "safari-testove@example.com")
    drv.get(c["baza"] + c["stranitsi"].get("registratsiya", "/register"))
    chakai(drv, "return document.readyState === 'complete'", 40)
    if not chakai(drv, "return !!document.querySelector('input[name=email]')", 20):
        return False, "няма форма за регистрация"
    time.sleep(3)  # Turnstile (на тестовия сайт е меко)
    pw = "St-" + _s.token_urlsafe(14) + "!9"
    drv.execute_script(
        """const [ime,em,pw]=arguments; const f=document.querySelector('input[name=email]').form;
        const set=(n,v)=>{const i=f.querySelector('input[name='+n+']'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(i,v); i.dispatchEvent(new Event('input',{bubbles:true}));};
        set('displayName',ime); set('email',em); set('password',pw); set('password2',pw);
        for (const n of ['age','terms']) { const i=f.querySelector('input[name='+n+']'); if(!i.checked) i.click(); }
        f.querySelector('button.btn-gold').click();""",
        "Safari Тест", imeyl, pw,
    )
    if not chakai(drv, "return /Провери пощата си/.test(document.body.innerText||'')", 30):
        err = drv.execute_script("return [...document.querySelectorAll('[role=alert], .text-danger')].map(e=>e.textContent.trim()).filter(Boolean).join(' / ').slice(0,140)")
        return False, f"няма „Провери пощата си“; съобщение: {err or 'няма'}"
    d = drv.execute_script(
        r"""const em=arguments[0]; const box=[...document.querySelectorAll('[role=status]')].find(e=>/Провери пощата си/.test(e.textContent));
        if(!box) return null; const t=box.innerText; const bs=[...box.querySelectorAll('button')];
        const pak=bs.find(b=>/Прати пак/.test(b.textContent)); const q=box.getBoundingClientRect();
        return {skrit:!t.includes(em)&&/•+@example\.com/.test(t), pak:pak?pak.disabled:null, pakT:pak?/0:\d\d/.test(pak.textContent):false,
          smeni:!!bs.find(b=>/Смени имейла/.test(b.textContent)), vhod:!!box.querySelector('a[href="/login"]'), svg:box.querySelectorAll('svg').length,
          pobira:q.left>=0&&q.right<=innerWidth+1, emoji:/\p{Extended_Pictographic}/u.test(t)};""",
        imeyl,
    )
    if not d:
        return False, "текстът го има, но няма блок role=status"
    drv.execute_script("const b=[...document.querySelectorAll('button')].find(b=>/Смени имейла/.test(b.textContent)); if(b) b.click();")
    time.sleep(1)
    vrashta = drv.execute_script("const i=document.querySelector('input[name=email]'); return !!i && i.value===arguments[0];", imeyl)
    ok = d["skrit"] and d["pak"] is True and d["pakT"] and d["smeni"] and d["vhod"] and d["svg"] > 0 and d["pobira"] and not d["emoji"] and vrashta
    return ok, (f"адрес скрит {d['skrit']}, „Прати пак (0:..)“ заключен {d['pak'] and d['pakT']}, „Смени имейла“ {d['smeni']} → формата с имейла {vrashta}, "
                f"„Към вход“ {d['vhod']}, SVG иконка {d['svg'] > 0}, побира се {d['pobira']}, емоджи {d['emoji']}")


def hidratatsiya(drv, c, sensoren):
    """React #418 (несъответствие при хидратация) на публичните страници. Конзолата на Safari се чете само на iPhone
    (Appium); safaridriver на Mac не дава конзолата → н/п."""
    if not sensoren:
        return None, "Mac: safaridriver не дава конзолата – проверява се на iPhone"
    import re as _re
    try:
        drv.execute("getLog", {"type": "safariConsole"})  # изчиства натрупаното
    except Exception as e:
        return None, f"конзолата е недостъпна ({type(e).__name__})"
    lose = []
    for pat in c.get("hidratatsiya", ["/", "/privacy", "/terms", "/contact", "/register", "/login"]):
        drv.get(c["baza"] + pat)
        chakai(drv, "return document.readyState === 'complete'", 40)
        time.sleep(3)
        for x in drv.execute("getLog", {"type": "safariConsole"})["value"]:
            m = str(x.get("message", ""))
            if _re.search(r"#418|#423|#425|Hydration|hydrat", m, _re.I):
                lose.append(pat)
                break
    return len(lose) == 0, ("няма React #418 на " + ", ".join(c.get("hidratatsiya", []) or ["6 страници"])) if not lose else ("React #418/хидратация на: " + ", ".join(sorted(set(lose))))


def dvigatel(drv, sensoren):
    """Кой плейър върви (window.__mrDiag.engine). От v1.4.5 на iPhone, iPad и Safari за Mac – винаги вграденият HLS (AirPlay)."""
    d = drv.execute_script("const m=window.__mrDiag||{}; return {e:m.engine||null, f:!!m.fallback};")
    return d["e"] == "native", f"двигател {d['e']}, превключен {d['f']}"


def airplay(drv, sensoren):
    """v1.4.5: готов ли е плейърът за AirPlay. Истински телевизор тук няма – проверява се всичко, от което зависи прехвърлянето:
    адресът е истински (не blob:), предаването е позволено, бутонът го има (iPhone); после се имитира „прехвърлено“
    (същото събитие, което праща Safari) – видеото трябва да е H.264, да не спира и да има надпис; после – край."""
    st = """const v=document.querySelector('.mr-player video')||document.querySelector('video');
      const s=v.currentSrc||v.src||''; const m=/\\/hls\\/([^/]+)\\/index\\.m3u8/.exec(s);
      return {blob:s.startsWith('blob:'), pl:m?m[1]:(/master\\.m3u8/.test(s)?'master':'?'), dr:v.disableRemotePlayback===true, t:v.currentTime, p:v.paused, err:v.error?v.error.code:null,
        api:typeof v.webkitShowPlaybackTargetPicker, attr:v.getAttribute('x-webkit-airplay'), btn:document.querySelectorAll('[data-mr-airplay]').length, nad:document.querySelectorAll('[data-mr-air]').length};"""
    drv.execute_script("const v=document.querySelector('video'); if(v.paused){v.play().catch(()=>{});}")
    chakai(drv, "const v=document.querySelector('video'); return !v.paused && v.readyState>=3;", 15)
    a = drv.execute_script(st)
    if a["api"] != "function":
        return (not a["blob"]) and (not a["dr"]), f"този Safari няма AirPlay API (симулатор) – адресът: {a}"
    imit = """const v=document.querySelector('.mr-player video')||document.querySelector('video');
      Object.defineProperty(v,'webkitCurrentPlaybackTargetIsWireless',{get:()=>arguments_on,configurable:true}); v.dispatchEvent(new Event('webkitcurrentplaybacktargetiswirelesschanged'));"""
    drv.execute_script("const arguments_on=true;" + imit)
    time.sleep(3)
    chakai(drv, "const v=document.querySelector('video'); return !v.paused && v.readyState>=3;", 15)
    b = drv.execute_script(st)
    time.sleep(2)
    b2 = drv.execute_script(st)
    drv.execute_script("const arguments_on=false;" + imit)
    time.sleep(1)
    k = drv.execute_script(st)
    ok = (not a["blob"]) and (not a["dr"]) and a["attr"] == "allow" and (a["btn"] == 1 or not sensoren) and (not b["blob"]) and b["pl"].startswith("720p") \
        and b["nad"] == 1 and b2["t"] > b["t"] and abs(b["t"] - a["t"]) < 25 and k["nad"] == 0 and k["err"] is None
    return ok, f"преди {a} | прехвърлено {b} → {round(b2['t'] - b['t'], 1)} с | край {k}"


def pusni_vsichko(drv, c, ustroystvo, papka, sensoren):
    """Пуска всички проверки за едно устройство и връща списък с резултати."""
    rez = []
    samo = c.get("samo")  # по желание: само тези проверки (напр. в режим „дим“)

    def zapishi(ime, fn):
        if samo and not any(ime.startswith(x) for x in samo):
            return True
        if os.environ.get("BEZ_PROVERKA") and ime.startswith(os.environ["BEZ_PROVERKA"]):
            rez.append({"ustroystvo": ustroystvo, "proverka": ime, "ok": None, "belezhka": "пропусната нарочно на живия сайт", "sek": 0})
            return True
        t0 = time.time()
        try:
            ok, bel = fn()
        except Exception as e:  # една счупена проверка не спира останалите
            ok, bel = False, "грешка: " + str(e).split("\n")[0][:120]
        rez.append({"ustroystvo": ustroystvo, "proverka": ime, "ok": ok, "belezhka": bel, "sek": round(time.time() - t0, 1)})
        snimka(drv, papka, f"{len(rez):02d}-{ime}")
        print(f"[{ustroystvo}] {ime}: {'OK' if ok else ('н/п' if ok is None else 'ПРОБЛЕМ')} – {bel}", flush=True)
        return ok

    for ime, pat in c["stranitsi"].items():
        if ime == "video":
            continue
        zapishi("страница " + ime, lambda pat=pat: zarezhdane(drv, c, pat))
        if ime == c.get("kartinki_na", "nachalo"):
            zapishi("картинки и скелети", lambda: kartinki(drv, c))

    # нови проверки (proverka2) – преди видеото, защото при паднало видео функцията спира
    if c["stranitsi"].get("marbiton"):
        zapishi("рийл 9:16 и бутоните в кадъра", lambda: riyl_9x16(drv, c))
        zapishi("MarbiTon без емоджи (вкл. ▶)", lambda: emoji_interfeys(drv))
    zapishi("„Провери пощата си“ (1780)", lambda: proveri_poshtata(drv, c))
    zapishi("React #418 на публичните страници", lambda: hidratatsiya(drv, c, sensoren))

    if not zapishi("видео страница", lambda: zarezhdane(drv, c, c["stranitsi"]["video"])):
        return rez
    zapishi("видео без емоджи (вкл. ▶)", lambda: emoji_interfeys(drv))
    if not zapishi("видео тръгва", lambda: pusni(drv, c)):
        zapishi("диагн. стек на грешката", lambda: stek(drv, c))
        return rez
    zapishi("плейър на iPhone = вграден HLS", lambda: dvigatel(drv, sensoren))
    zapishi("превъртане 50/95%", lambda: prevartane(drv))
    zapishi("AirPlay – готов ли е плейърът", lambda: airplay(drv, sensoren))
    if sensoren:
        zapishi("двоен тап ±15 с", lambda: dvoen_tap(drv))
    else:
        zapishi("преглед на кадъра", lambda: pregled(drv, c))
    zapishi("плъзгач за звука", lambda: zvuk(drv, sensoren))
    zapishi("мини-плейър при скрол", lambda: mini_pleyar(drv))
    zapishi("картина в картина", lambda: pip(drv, c))
    return rez
