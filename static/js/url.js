function retrieve_url(input_id, display_id) {
    const preview = document.getElementById(display_id);
    const text = document.getElementById(input_id).value;
    const urlRegex = /(https?:\/\/[^\s]+|www\.[^\s]+)/gi;
    const matches = text.match(urlRegex);

    preview.replaceChildren();
    if (!matches) {
        return;
    }

    preview.appendChild(document.createTextNode('🔗 '));
    matches.forEach((url, index) => {
        let link = url;
        if (!/^https?:\/\//i.test(link)) {
            link = 'https://' + link;
        }

        let parsed;
        try {
            parsed = new URL(link);
        } catch (e) {
            parsed = null;
        }

        if (index > 0) {
            preview.appendChild(document.createTextNode(' • '));
        }

        if (parsed && (parsed.protocol === 'http:' || parsed.protocol === 'https:')) {
            const a = document.createElement('a');
            a.href = parsed.href;
            a.target = '_blank';
            a.rel = 'noopener noreferrer';
            a.textContent = url;
            preview.appendChild(a);
        } else {
            preview.appendChild(document.createTextNode(url));
        }
    });
}