const API = 'http://127.0.0.1:8765';

const post = (path, body) => fetch(`${API}/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
});

// Runs inside the page. Must be self-contained.
function collect() {
    const sel = getSelection();
    if (!sel.rangeCount || sel.isCollapsed) return null;
    const range = sel.getRangeAt(0);
    const root = range.commonAncestorContainer;
    const walker = document.createTreeWalker(
        root.nodeType === 3 ? root.parentNode : root, NodeFilter.SHOW_TEXT);
    const BLOCK = 'p,div,li,td,th,h1,h2,h3,h4,h5,h6,blockquote,pre,section,article';

    let text = '', map = [], prev = null;
    for (let n; (n = walker.nextNode());) {
        if (!range.intersectsNode(n)) continue;
        const from = n === range.startContainer ? range.startOffset : 0;
        const to = n === range.endContainer ? range.endOffset : n.length;
        if (from >= to) continue;
        const block = n.parentElement && n.parentElement.closest(BLOCK);
        if (prev && block !== prev) { text += '\n'; map.push(null); }
        prev = block;
        let i = from;
        for (const ch of n.data.slice(from, to)) { text += ch; map.push([n, i]); i += ch.length; }
    }

    // surrounding block + offset of the selection inside it (for the accentor's context)
    const el = root.nodeType === 3 ? root.parentElement : root;
    const blockEl = el.closest(BLOCK) || el;
    const all = document.createRange(); all.selectNodeContents(blockEl);
    const pre = document.createRange();
    pre.setStart(blockEl, 0); pre.setEnd(range.startContainer, range.startOffset);

    globalThis.__yo = {
        map, rng: [range.startContainer, range.startOffset,
        range.endContainer, range.endOffset]
    };
    return { text, context: all.toString(), offset: pre.toString().length };
}

// Also runs inside the page.
function apply(offsets) {
    const st = globalThis.__yo;
    if (!st) return 0;
    let n = 0;
    for (const k of offsets) {
        const e = st.map[k];
        if (!e) continue;
        const [node, i] = e, c = node.data[i];
        if (c === 'е' || c === 'Е') { node.replaceData(i, 1, c === 'е' ? 'ё' : 'Ё'); n++; }
    }
    const [sc, so, ec, eo] = st.rng;
    const r = document.createRange(); r.setStart(sc, so); r.setEnd(ec, eo);
    const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    globalThis.__yo = null;
    return n;
}

// Runs in the service worker.
chrome.commands.onCommand.addListener(async (cmd, tab) => {

    if (cmd === 'stop') { post('stop', {}); return; }
    
    const run = (func, args = []) =>
        chrome.scripting.executeScript({ target: { tabId: tab.id }, func, args })
            .then(r => r[0].result);

    const sel = await run(collect);
    if (!sel || !sel.text.trim()) return;

    if (cmd === 'speak') post('speak', { text: sel.text.trim() });

    const { offsets } = await (await post('yo', sel)).json();
    if (offsets.length) await run(apply, [offsets]);
});