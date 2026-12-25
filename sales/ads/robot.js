// Brand mascot, drawn as SVG so it stays sharp at any size.
document.querySelectorAll('.robot').forEach(e=>e.innerHTML=`<svg viewBox="0 0 440 470" width="100%">
<defs><linearGradient id="w" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#fff"/><stop offset="1" stop-color="#cfdcf2"/></linearGradient>
<linearGradient id="n" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#1b3a78"/><stop offset="1" stop-color="#071533"/></linearGradient>
<linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#43b4ff"/><stop offset="1" stop-color="#1557e6"/></linearGradient></defs>
<path d="M200 70V36" stroke="#1b3a78" stroke-width="12"/><circle cx="200" cy="26" r="22" fill="#22b75a"/><circle cx="193" cy="19" r="7" fill="#a6f0bf"/>
<path d="M300 336C372 336 406 304 402 250" fill="none" stroke="url(#w)" stroke-width="44" stroke-linecap="round"/>
<circle cx="402" cy="236" r="29" fill="url(#n)"/><path d="M402 226V180" stroke="#12295a" stroke-width="20" stroke-linecap="round"/>
<path d="M106 292H294Q322 300 322 350V470H78V350Q78 300 106 292Z" fill="url(#w)"/>
<rect x="28" y="140" width="44" height="86" rx="22" fill="url(#b)"/><rect x="328" y="140" width="44" height="86" rx="22" fill="url(#b)"/>
<rect x="48" y="62" width="304" height="236" rx="100" fill="url(#w)"/><rect x="78" y="98" width="244" height="164" rx="70" fill="url(#n)"/>
<path d="M126 178q22-34 44 0M230 178q22-34 44 0" fill="none" stroke="#5fe3ff" stroke-width="12" stroke-linecap="round"/><path d="M178 206q22 24 44 0" fill="none" stroke="#5fe3ff" stroke-width="10" stroke-linecap="round"/>
<path d="M70 372H290L312 470H48Z" fill="url(#n)"/><circle cx="180" cy="422" r="17" fill="none" stroke="#5fe3ff" stroke-width="9"/>
</svg>`)
