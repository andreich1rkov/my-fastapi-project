window.addEventListener('load', () => {
    const style = document.createElement('style');
    style.innerHTML = `
        .request-url pre { cursor: pointer !important; color: #61affe !important; text-decoration: underline !important; font-weight: bold !important; }
        .request-url pre:hover { color: #4990e2 !important; }
    `;
    document.head.appendChild(style);

    document.addEventListener('click', (e) => {
        const pre = e.target.closest && e.target.closest('.request-url pre');
        if (!pre) return;
        const url = pre.textContent.trim();
        if (url.startsWith('http://') || url.startsWith('https://')) {
            window.open(url, '_blank', 'noopener');
        }
    });
});