// 모든 페이지에 공통으로 쓰는 로그인 버튼·하단(푸터) 문구.
// 푸터 링크와 로그인 버튼은 15개 언어로, 사업자 정보는 한국어가 아닐 때 항목명만 영어로 보인다(값은 그대로).
// 쓰는 법: 문구를 바꿀 요소에 data-sc="키"를 달고 applySiteCopy(언어코드)를 부른다.
(function () {
  const LINKS = {
    ko: { login: '로그인', pricing: '이용요금', terms: '이용약관', privacy: '개인정보처리방침', refund: '환불정책' },
    en: { login: 'Log in', pricing: 'Pricing', terms: 'Terms of Service', privacy: 'Privacy Policy', refund: 'Refund Policy' },
    ja: { login: 'ログイン', pricing: '料金', terms: '利用規約', privacy: 'プライバシーポリシー', refund: '返金ポリシー' },
    es: { login: 'Iniciar sesión', pricing: 'Precios', terms: 'Términos de servicio', privacy: 'Política de privacidad', refund: 'Política de reembolso' },
    fr: { login: 'Connexion', pricing: 'Tarifs', terms: "Conditions d'utilisation", privacy: 'Politique de confidentialité', refund: 'Politique de remboursement' },
    de: { login: 'Anmelden', pricing: 'Preise', terms: 'Nutzungsbedingungen', privacy: 'Datenschutzerklärung', refund: 'Rückerstattungsrichtlinie' },
    pt: { login: 'Entrar', pricing: 'Preços', terms: 'Termos de uso', privacy: 'Política de privacidade', refund: 'Política de reembolso' },
    th: { login: 'เข้าสู่ระบบ', pricing: 'ราคา', terms: 'ข้อกำหนดการใช้งาน', privacy: 'นโยบายความเป็นส่วนตัว', refund: 'นโยบายการคืนเงิน' },
    ru: { login: 'Войти', pricing: 'Цены', terms: 'Условия использования', privacy: 'Политика конфиденциальности', refund: 'Политика возврата' },
    zh: { login: '登录', pricing: '价格', terms: '服务条款', privacy: '隐私政策', refund: '退款政策' },
    it: { login: 'Accedi', pricing: 'Prezzi', terms: 'Termini di servizio', privacy: 'Informativa sulla privacy', refund: 'Politica di rimborso' },
    id: { login: 'Masuk', pricing: 'Harga', terms: 'Ketentuan Layanan', privacy: 'Kebijakan Privasi', refund: 'Kebijakan Pengembalian Dana' },
    vi: { login: 'Đăng nhập', pricing: 'Bảng giá', terms: 'Điều khoản dịch vụ', privacy: 'Chính sách quyền riêng tư', refund: 'Chính sách hoàn tiền' },
    tr: { login: 'Giriş yap', pricing: 'Fiyatlar', terms: 'Kullanım Koşulları', privacy: 'Gizlilik Politikası', refund: 'İade Politikası' },
    pl: { login: 'Zaloguj się', pricing: 'Cennik', terms: 'Regulamin', privacy: 'Polityka prywatności', refund: 'Polityka zwrotów' },
  };
  // 사업자 정보: 한국어는 법정 표기 그대로, 그 밖의 언어는 항목명만 영어
  const BIZ = {
    ko: { company: '상호명', ceo: '대표자', bizno: '사업자등록번호', address: '주소', phone: '전화',
          mailorder: '통신판매업 신고번호', contact: '문의', resp_pre: '모든 거래에 대한 책임과 환불, 민원 등은 ',
          resp_post: '에서 진행합니다.', cs: '민원담당자', brand: '울트라타로' },
    en: { company: 'Company', ceo: 'Representative', bizno: 'Business Reg. No.', address: 'Address', phone: 'Phone',
          mailorder: 'Mail-Order Sales Reg. No.', contact: 'Contact', resp_pre: 'All transactions, refunds and complaints are handled by ',
          resp_post: '.', cs: 'Complaints Officer', brand: 'Ultra Tarot' },
  };

  function siteCopy(lang) {
    return Object.assign({}, BIZ.en, LINKS.en, lang === 'ko' ? BIZ.ko : {}, LINKS[lang] || {});
  }

  function applySiteCopy(lang) {
    const c = siteCopy(lang);
    document.querySelectorAll('[data-sc]').forEach(el => {
      const v = c[el.dataset.sc];
      if (v != null) el.textContent = v;
    });
  }

  window.siteCopy = siteCopy;
  window.applySiteCopy = applySiteCopy;
})();
