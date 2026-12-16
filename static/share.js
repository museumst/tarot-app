/*
 * 리딩 결과 공유 (본 사이트와 저장한 리딩 페이지가 함께 쓴다)
 * 결과를 브랜드 이미지로 만들어 네이티브 공유 시트(모바일)로 넘기고,
 * 지원하지 않는 환경(주로 데스크톱)에서는 공유 모달(이미지 복사·저장, 링크 복사, SNS)을 띄운다.
 *
 * UltraShare.open({ question, cards: [{ image_file, name }], body, strings })
 *   strings: { text, modalTitle, copyImage, saveImage, copiedImage, ready, failed }, kakao(true면 카카오톡 버튼 표시)
 *   notify(msg, ms) 를 넘기면 그걸로 알림을 띄우고, 없으면 내장 토스트를 쓴다.
 */
(function (root) {
  const SHARE_URL = 'https://ultratarot.com';
  // 카카오톡 공유(데스크톱 한국어용). JavaScript 키는 브라우저에 노출되는 공개 키이며,
  // 카카오 개발자 콘솔에 등록한 도메인에서만 동작한다.
  const KAKAO_JS_KEY = '5a7aca99b7cc554884fb52cc214dbbcc';
  const KAKAO_SDK_URL = 'https://t1.kakaocdn.net/kakao_js_sdk/2.7.4/kakao.min.js';
  const KAKAO_SDK_INTEGRITY = 'sha384-DKYJZ8NLiK8MN4/C5P2dtSmLQ4KwPaoqAfyA/DfmEc1VDxu4yyC7wy6K1Hs90nka';

  function loadImg(src) {
    return new Promise((resolve) => {
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = () => resolve(null);
      im.src = src;   // 동일 출처(/images)라 canvas가 오염되지 않음
    });
  }

  // 한국어는 공백 기준 줄바꿈이 잘 안 되므로 글자 단위로 감싼다
  function wrapLines(ctx, text, maxW, maxLines = Infinity) {
    const lines = [];
    let cur = '';
    for (const ch of text) {
      if (ch === '\n') { lines.push(cur); cur = ''; if (lines.length >= maxLines) break; continue; }
      const test = cur + ch;
      if (ctx.measureText(test).width > maxW && cur) {
        lines.push(cur); cur = ch;
        if (lines.length >= maxLines) break;
      } else { cur = test; }
    }
    if (lines.length < maxLines && cur) lines.push(cur);
    if (lines.length === maxLines) {
      const last = lines[maxLines - 1];
      if (last && ctx.measureText(last).width > maxW - 30) {
        lines[maxLines - 1] = last.slice(0, -2) + '…';
      }
    }
    return lines;
  }

  function canvasToBlob(cv, mime = 'image/jpeg', q = 0.9) {
    return new Promise((resolve) => cv.toBlob(resolve, mime, q));
  }

  async function buildCanvas({ question, cards: allCards, body: rawBody }) {
    const W = 1080;
    const cv = document.createElement('canvas');
    cv.width = W;
    const ctx = cv.getContext('2d');

    const q = question || '';
    ctx.font = '400 34px "Noto Sans KR", sans-serif';
    const questionLines = q ? wrapLines(ctx, `“${q}”`, W - 160, 2) : [];
    const cardTop = q ? 176 + questionLines.length * 46 + 14 : 186;
    const cards = (allCards || []).slice(0, 5);
    const n = Math.max(cards.length, 1);
    const cw = Math.min(190, Math.floor((W - 120) / n) - 16);
    const ch = Math.round(cw * 1.72);
    const gap = 16;
    const totalW = n * cw + (n - 1) * gap;
    const bodyTop = cardTop + ch + 84;
    const body = String(rawBody || '').replace(/\r\n?/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
    ctx.font = '300 30px "Noto Sans KR", sans-serif';
    const bodyLines = wrapLines(ctx, body, W - 160);
    const H = Math.max(1350, bodyTop + bodyLines.length * 46 + 170);
    cv.height = H;

    // 배경
    ctx.fillStyle = '#0d0d1a';
    ctx.fillRect(0, 0, W, H);
    const g = ctx.createRadialGradient(W / 2, H * 0.34, 40, W / 2, H * 0.34, W * 0.85);
    g.addColorStop(0, 'rgba(60,48,110,.55)');
    g.addColorStop(1, 'rgba(13,13,26,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    // 별
    for (let i = 0; i < 120; i++) {
      const x = Math.random() * W, y = Math.random() * H, r = Math.random() < 0.15 ? 2 : 1;
      ctx.fillStyle = `rgba(255,255,255,${0.25 + Math.random() * 0.5})`;
      ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
    }

    ctx.textAlign = 'center';

    // 헤더
    ctx.fillStyle = '#d9bf8e';
    ctx.font = '700 52px "Noto Sans KR", sans-serif';
    ctx.fillText('✨ 울트라타로', W / 2, 108);

    // 질문
    let y = 176;
    if (q) {
      ctx.fillStyle = 'rgba(232,227,216,.92)';
      ctx.font = '400 34px "Noto Sans KR", sans-serif';
      questionLines.forEach((ln) => { ctx.fillText(ln, W / 2, y); y += 46; });
      y += 14;
    } else {
      y = 186;
    }

    // 카드 (최대 5장)
    const imgs = await Promise.all(cards.map((c) => loadImg(`/images/${c.image_file}`)));
    const cxp = (W - totalW) / 2;

    imgs.forEach((im, i) => {
      const x = cxp + i * (cw + gap);
      ctx.fillStyle = '#c4a96b';
      ctx.fillRect(x - 3, cardTop - 3, cw + 6, ch + 6);   // 금색 테두리
      if (im) ctx.drawImage(im, x, cardTop, cw, ch);
      else { ctx.fillStyle = '#1a1730'; ctx.fillRect(x, cardTop, cw, ch); }
      // 카드 이름
      ctx.fillStyle = '#d9bf8e';
      ctx.font = '500 21px "Noto Sans KR", sans-serif';
      const nm = cards[i].name || '';
      const short = nm.length > 10 ? nm.slice(0, 9) + '…' : nm;
      ctx.fillText(short, x + cw / 2, cardTop + ch + 30);
    });

    // 해설 전체
    ctx.fillStyle = 'rgba(232,227,216,.88)';
    ctx.font = '300 30px "Noto Sans KR", sans-serif';
    ctx.textAlign = 'left';
    bodyLines.forEach((ln, i) => ctx.fillText(ln, 80, bodyTop + i * 46));

    // 푸터
    ctx.textAlign = 'center';
    ctx.fillStyle = '#c4a96b';
    ctx.fillRect(W / 2 - 60, H - 105, 120, 2);
    ctx.font = '400 26px "Noto Sans KR", sans-serif';
    ctx.fillText('ultratarot.com', W / 2, H - 50);

    return cv;
  }

  // 저장 파일명: ultratarot_YYMMDD_HHMM.jpg (사용자 현지 시각, 중복 방지)
  function fileName(date = new Date()) {
    const p = (n) => String(n).padStart(2, '0');
    const d = `${p(date.getFullYear() % 100)}${p(date.getMonth() + 1)}${p(date.getDate())}`;
    return `ultratarot_${d}_${p(date.getHours())}${p(date.getMinutes())}.jpg`;
  }

  // ── 카카오톡 공유 ──
  // SDK는 모달이 열릴 때 불러오고 이미지도 미리 올려 둔다. 클릭 시점에 바로 공유 창을 열어야
  // 브라우저의 팝업 차단을 피할 수 있다.
  let kakaoSdk = null;
  function loadKakao() {
    if (kakaoSdk) return kakaoSdk;
    kakaoSdk = new Promise((resolve, reject) => {
      const ready = () => {
        try {
          if (!root.Kakao.isInitialized()) root.Kakao.init(KAKAO_JS_KEY);
          resolve(root.Kakao);
        } catch (e) { reject(e); }
      };
      if (root.Kakao) { ready(); return; }
      const sc = document.createElement('script');
      sc.src = KAKAO_SDK_URL;
      sc.integrity = KAKAO_SDK_INTEGRITY;
      sc.crossOrigin = 'anonymous';
      sc.onload = ready;
      sc.onerror = () => reject(new Error('kakao sdk load failed'));
      document.head.appendChild(sc);
    });
    kakaoSdk.catch(() => { kakaoSdk = null; });
    return kakaoSdk;
  }

  async function uploadToKakao(cv) {
    const Kakao = await loadKakao();
    const blob = await canvasToBlob(cv, 'image/jpeg', 0.9);
    if (!blob) throw new Error('image encode failed');
    const dt = new DataTransfer();
    dt.items.add(new File([blob], fileName(), { type: 'image/jpeg' }));
    const res = await Kakao.Share.uploadImage({ file: dt.files });
    return { Kakao, url: res.infos.original.url, width: cv.width, height: cv.height };
  }

  /* ── 모달 (처음 열 때 한 번만 만든다) ── */
  const CSS = `
    #ultrashare-modal { display:none; position:fixed; inset:0; z-index:9500; background:rgba(0,0,0,.72); align-items:center; justify-content:center; padding:20px; }
    #ultrashare-modal.open { display:flex; }
    #ultrashare-box { background:linear-gradient(160deg,#16122a,#1e1836); border:1px solid rgba(196,169,107,.3); border-radius:16px; padding:26px 24px; width:100%; max-width:420px; max-height:90vh; overflow-y:auto; position:relative; text-align:center; }
    #ultrashare-close { position:absolute; top:12px; right:14px; background:none; border:none; color:#9a97a8; font-size:1.1rem; cursor:pointer; }
    #ultrashare-title { font-family:'Noto Sans KR',sans-serif; color:#c4a96b; font-size:1.15rem; margin:0 0 16px; }
    #ultrashare-preview { width:100%; max-height:42vh; object-fit:contain; border-radius:10px; border:1px solid rgba(196,169,107,.25); background:#0d0d1a; margin-bottom:18px; }
    .ultrashare-actions { display:flex; flex-direction:column; gap:8px; margin-bottom:16px; }
    .ultrashare-act { display:flex; align-items:center; justify-content:center; gap:8px; background:rgba(196,169,107,.1); border:1px solid rgba(196,169,107,.4); color:#d9bf8e; border-radius:9px; padding:11px; font-size:.88rem; cursor:pointer; font-family:'Noto Sans KR',sans-serif; transition:background .2s,border-color .2s; }
    .ultrashare-act:hover { background:rgba(196,169,107,.22); border-color:#c4a96b; }
    .ultrashare-act svg { width:1.15em; height:1.15em; flex-shrink:0; }
    .ultrashare-sns { display:flex; gap:10px; justify-content:center; }
    .ultrashare-sns button { width:46px; height:46px; border-radius:50%; background:rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.18); color:#e8e3d8; font-size:.82rem; font-weight:700; cursor:pointer; transition:background .2s,transform .15s; }
    .ultrashare-sns #ultrashare-kakao { background:#fee500; border-color:#fee500; display:flex; align-items:center; justify-content:center; padding:0; }
    .ultrashare-sns #ultrashare-kakao[hidden] { display:none; }
    .ultrashare-sns #ultrashare-kakao:hover { background:#ffee33; }
    .ultrashare-sns button:hover { background:rgba(255,255,255,.16); transform:translateY(-2px); }
    #ultrashare-toast { position:fixed; left:50%; bottom:32px; transform:translateX(-50%) translateY(20px); z-index:9600; max-width:90vw; padding:11px 20px; border-radius:24px; background:rgba(30,24,54,.96); border:1px solid rgba(196,169,107,.45); color:#e8e3d8; font-size:.88rem; opacity:0; pointer-events:none; transition:opacity .25s,transform .25s; }
    #ultrashare-toast.show { opacity:1; transform:translateX(-50%) translateY(0); }
  `;
  const SVG = 'xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"';
  const HTML = `
    <div id="ultrashare-box">
      <button id="ultrashare-close" type="button">✕</button>
      <h3 id="ultrashare-title"></h3>
      <img id="ultrashare-preview" alt="" />
      <div class="ultrashare-actions">
        <button class="ultrashare-act" id="ultrashare-copy-image" type="button"><svg ${SVG}><rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/></svg><span></span></button>
        <button class="ultrashare-act" id="ultrashare-save-image" type="button"><svg ${SVG}><path d="M12 17V3"/><path d="m6 11 6 6 6-6"/><path d="M19 21H5"/></svg><span></span></button>
      </div>
      <div class="ultrashare-sns">
        <button type="button" id="ultrashare-kakao" hidden aria-label="KakaoTalk"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path fill="#191919" d="M12 3C6.48 3 2 6.58 2 11c0 2.8 1.86 5.27 4.66 6.67l-.95 3.5c-.08.3.26.54.52.37l4.17-2.74c.53.07 1.06.1 1.6.1 5.52 0 10-3.58 10-8s-4.48-8-10-8z"/></svg></button>
        <button type="button" data-sns="x">𝕏</button>
        <button type="button" data-sns="facebook">f</button>
        <button type="button" data-sns="threads">@</button>
        <button type="button" data-sns="line">LINE</button>
      </div>
    </div>`;

  let current = { canvas: null, strings: {}, notify: null, kakao: false, kakaoJob: null };

  function toast(msg, ms = 2000) {
    if (current.notify) { current.notify(msg, ms); return; }
    let el = document.getElementById('ultrashare-toast');
    if (!el) { el = document.createElement('div'); el.id = 'ultrashare-toast'; document.body.appendChild(el); }
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => el.classList.remove('show'), ms);
  }

  function closeModal() {
    document.getElementById('ultrashare-modal')?.classList.remove('open');
  }

  function ensureModal() {
    if (document.getElementById('ultrashare-modal')) return;
    const style = document.createElement('style');
    style.textContent = CSS;
    document.head.appendChild(style);
    const modal = document.createElement('div');
    modal.id = 'ultrashare-modal';
    modal.innerHTML = HTML;
    document.body.appendChild(modal);

    modal.addEventListener('click', (e) => { if (e.target === modal) closeModal(); });
    document.getElementById('ultrashare-close').addEventListener('click', closeModal);

    // 이미지 클립보드 복사 (카톡 데스크톱·슬랙 등에 바로 붙여넣기)
    document.getElementById('ultrashare-copy-image').addEventListener('click', async () => {
      if (!current.canvas) return;
      try {
        const png = await canvasToBlob(current.canvas, 'image/png');
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': png })]);
        toast(current.strings.copiedImage, 2400);
      } catch (e) {
        console.warn('이미지 복사 미지원 → 저장으로 대체', e);
        document.getElementById('ultrashare-save-image').click();
      }
    });

    document.getElementById('ultrashare-save-image').addEventListener('click', async () => {
      if (!current.canvas) return;
      const blob = await canvasToBlob(current.canvas, 'image/jpeg', 0.9);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = fileName();
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      toast(current.strings.ready, 2400);
    });

    document.getElementById('ultrashare-kakao').addEventListener('click', async () => {
      if (!current.canvas) return;
      try {
        if (!current.kakaoJob) current.kakaoJob = uploadToKakao(current.canvas);
        const { Kakao, url, width, height } = await current.kakaoJob;
        Kakao.Share.sendDefault({
          objectType: 'feed',
          content: {
            title: current.strings.text || '울트라타로',
            imageUrl: url, imageWidth: width, imageHeight: height,
            link: { mobileWebUrl: SHARE_URL, webUrl: SHARE_URL },
          },
        });
      } catch (e) {
        console.error('[카카오 공유 실패]', e);
        current.kakaoJob = null;
        toast(current.strings.failed || 'Share failed');
      }
    });

    // SNS 공유는 링크를 넘긴다 (OG 태그 덕분에 미리보기 카드가 표시됨)
    modal.querySelectorAll('[data-sns]').forEach((b) => {
      b.addEventListener('click', () => {
        const text = encodeURIComponent(current.strings.text || '');
        const url = encodeURIComponent(SHARE_URL);
        const map = {
          x:        `https://twitter.com/intent/tweet?text=${text}&url=${url}`,
          facebook: `https://www.facebook.com/sharer/sharer.php?u=${url}`,
          threads:  `https://www.threads.net/intent/post?text=${text}%20${url}`,
          line:     `https://social-plugins.line.me/lineit/share?url=${url}`,
        };
        const target = map[b.dataset.sns];
        if (target) window.open(target, '_blank', 'noopener,noreferrer,width=600,height=640');
      });
    });
  }

  function openModal(cv, strings) {
    ensureModal();
    current.canvas = cv;
    document.getElementById('ultrashare-preview').src = cv.toDataURL('image/jpeg', 0.9);
    document.getElementById('ultrashare-title').textContent = strings.modalTitle || '';
    document.querySelector('#ultrashare-copy-image span').textContent = strings.copyImage || '';
    document.querySelector('#ultrashare-save-image span').textContent = strings.saveImage || '';
    const kakaoBtn = document.getElementById('ultrashare-kakao');
    kakaoBtn.hidden = !current.kakao;
    current.kakaoJob = null;
    if (current.kakao) {
      current.kakaoJob = uploadToKakao(cv);
      current.kakaoJob.catch(() => { current.kakaoJob = null; });   // 실패하면 클릭 때 다시 시도
    }
    document.getElementById('ultrashare-modal').classList.add('open');
  }

  // 결과 이미지를 만들어 공유한다. 모바일은 네이티브 공유 시트, 그 외는 모달.
  async function open({ question, cards, body, strings = {}, notify = null, kakao = false }) {
    current.strings = strings;
    current.kakao = kakao;
    current.notify = notify;
    try {
      const cv = await buildCanvas({ question, cards, body });

      // 1) 터치 기기(폰·태블릿)에서 이미지 공유가 가능하면 → 네이티브 공유 시트
      //    마우스 기반 데스크톱은 제외: 맥 사파리의 공유 시트 "복사하기"는 이미지+파일을 함께
      //    클립보드에 넣어 카톡 PC에 붙이면 2장이 되므로, 아래 모달(PNG 1장 복사)을 쓴다.
      const touch = (navigator.maxTouchPoints || 0) > 0;
      const jpg = touch ? await canvasToBlob(cv, 'image/jpeg', 0.9) : null;
      const file = jpg ? new File([jpg], fileName(), { type: 'image/jpeg' }) : null;
      if (file && navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], text: `${strings.text || ''} — ${SHARE_URL}` });
        return;
      }

      // 2) 그 외(데스크톱) → 공유 모달: 이미지 복사/저장, 링크 복사, SNS
      openModal(cv, strings);
    } catch (e) {
      if (e && e.name === 'AbortError') return;   // 사용자가 공유 취소
      console.error('[공유 실패]', e);
      toast(strings.failed || 'Share failed');
    }
  }

  root.UltraShare = { SHARE_URL, open, buildCanvas, wrapLines, canvasToBlob, fileName };
})(globalThis);
