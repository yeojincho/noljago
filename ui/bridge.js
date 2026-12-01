/* Transport only: original UI and game actions remain in app.js. */
(() => {
  const queue = [];
  let active = null;
  let started = false;
  let height = 0;
  // LAN HTTP에서는 randomUUID가 제공되지 않는다. 인증 토큰이 아닌
  // 요청 구분자이므로 페이지별 난수 접두사와 증가 번호를 사용한다.
  const requestPrefix = Array.from(crypto.getRandomValues(new Uint32Array(4)), n => n.toString(16)).join('-');
  let requestSequence = 0;
  const post = (type, payload = {}) => parent.postMessage({isStreamlitMessage: true, type, ...payload}, '*');
  function resize() {
    const next = Math.max(600, document.documentElement.scrollHeight, document.body.scrollHeight);
    if (next !== height) {
      height = next;
      post('streamlit:setFrameHeight', {height});
    }
  }
  function nextRequest() {
    if (active || !queue.length) return;
    active = queue.shift();
    post('streamlit:setComponentValue', {value: active.request, dataType: 'json'});
  }
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (path, options = {}) => {
    if (typeof path !== 'string' || !path.startsWith('/api/')) return nativeFetch(path, options);
    return new Promise((resolve, reject) => {
      const headers = new Headers(options.headers);
      let body;
      try { body = options.body ? JSON.parse(options.body) : null; }
      catch (error) { reject(error); return; }
      queue.push({resolve, request: {
        id: `${requestPrefix}-${++requestSequence}`, path, body,
        token: (headers.get('Authorization') || '').replace(/^Bearer /i, '')
      }});
      nextRequest();
    });
  };
  window.addEventListener('message', event => {
    if (event.source !== parent || event.data?.type !== 'streamlit:render') return;
    const args = event.data.args || {};
    const response = args.response;
    if (active && response?.id === active.request.id) {
      const completed = active;
      active = null;
      completed.resolve(new Response(JSON.stringify(response.body), {
        status: response.status, headers: {'Content-Type': 'application/json'}
      }));
      nextRequest();
    }
    if (!started) {
      started = true;
      const url = new URL(location.href);
      if (args.code) url.searchParams.set('code', args.code);
      history.replaceState(null, '', url);
      const script = document.createElement('script');
      script.src = './app.js?v=10';
      document.head.appendChild(script);
    }
    resize();
  });
  new ResizeObserver(resize).observe(document.body);
  post('streamlit:componentReady', {apiVersion: 1});
  resize();
})();
