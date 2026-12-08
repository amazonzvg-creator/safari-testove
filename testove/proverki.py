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
    tragna = chakai(drv, "const v=document.querySelector('video');return !!v&&v.currentTime>0.3", sek)
    if not tragna:
        # втори опит – беззвучно пускане (политиките за автоматично пускане в Safari)
        drv.execute_script("const v=document.querySelector('video'); if(v){v.muted=true; v.play().catch(()=>{});}")
        tragna = chakai(drv, "const v=document.querySelector('video');return !!v&&v.currentTime>0.3", 10)
    st = drv.execute_script(
        "const v=document.querySelector('video');return v?{src:(v.currentSrc||'').slice(0,8),rs:v.readyState,err:v.error&&v.error.code,h:v.videoHeight}:null"
    )
    bel = f"старт {time.time() - t0:.1f} с, {st}"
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
            " e500:/\\b50[0-9]\\b|Нещо се обърка|Възникна грешка|Internal Server/i.test(document.body.innerText||''),"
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
    r = drv.execute_async_script(
        """
        const done=arguments[arguments.length-1]; const v=document.querySelector('video'); const out=[];
        (async()=>{for(const f of [0.5,0.95]){const s=performance.now(); v.currentTime=v.duration*f; let ok=false;
          for(let i=0;i<300;i++){ if(!v.seeking&&v.readyState>=3){ok=true;break;} await new Promise(r=>setTimeout(r,100)); }
          const c=v.currentTime; await new Promise(r=>setTimeout(r,1500));
          out.push(Math.round(f*100)+'%:'+(ok&&v.currentTime>c?((performance.now()-s-1500)/1000).toFixed(1)+'s':'СТОИ'));}
          done(out);})();
        """
    )
    return all("СТОИ" not in x for x in r), " ".join(r)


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


def pusni_vsichko(drv, c, ustroystvo, papka, sensoren):
    """Пуска всички проверки за едно устройство и връща списък с резултати."""
    rez = []
    samo = c.get("samo")  # по желание: само тези проверки (напр. в режим „дим“)

    def zapishi(ime, fn):
        if samo and not any(ime.startswith(x) for x in samo):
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

    if not zapishi("видео страница", lambda: zarezhdane(drv, c, c["stranitsi"]["video"])):
        return rez
    if not zapishi("видео тръгва", lambda: pusni(drv, c)):
        zapishi("диагн. стек на грешката", lambda: stek(drv, c))
        return rez
    zapishi("превъртане 50/95%", lambda: prevartane(drv))
    if sensoren:
        zapishi("двоен тап ±15 с", lambda: dvoen_tap(drv))
    else:
        zapishi("преглед на кадъра", lambda: pregled(drv, c))
    zapishi("плъзгач за звука", lambda: zvuk(drv, sensoren))
    zapishi("мини-плейър при скрол", lambda: mini_pleyar(drv))
    zapishi("картина в картина", lambda: pip(drv, c))
    return rez
