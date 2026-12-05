// What goes where in the results section. Edit this file, not the renderers.
//
// figures: tried in order. A figure is chosen by its exact `id` first, then by keywords in its title
// (case-insensitive, any keyword matches). If nothing matches, the first unused figures of the module are shown.
// checks: a regex on the check name; checks no act claims are shown in the last act of that module.
// numbers: keys from modules[...].numbers; `hero` is the big figure, `err` its uncertainty.
// figure `text`: the two paragraphs beside the chart ("Čo vidíme" / "Čo z toho plynie"). `{key}` is replaced by that
// number of the module, formatted like the facts; a sentence whose number is missing is left out. No `text` = the
// chart runs full width.

// figure `help`: the "?" dialog on the chart ("Na čom to stojí"): `basis` (paragraphs: data, method, law),
// `formulas` ([formula, one sentence], each exactly what the code computes), `symbols` ([symbol, meaning], every
// symbol of the formulas). Strings are HTML (sub, sup, &lt;). The pieces below are shared by several dialogs.
// fr(n, d): a stacked fraction; screen readers get the hidden "(n)/(d)". dl(c): a bracket stretched to its height.
const sr = s => `<span class="frac__sr">${s}</span>`;
const grp = s => ([...s.replace(/<[^>]*>/g, '')].length > 1 ? sr('(') + s + sr(')') : s);
const fr = (n, d) => `<span class="frac"><span>${grp(n)}</span>${sr('/')}<span>${grp(d)}</span></span>`;
const dl = c => `<span class="dl">${c}</span>`;
const ra = fr('r', 'a');
const Fm = {
  model: [`${fr('ΔF', 'F')} = S · ${fr('[1 − 3 sin²i · sin²(ν − ω)]', `${dl('(')}${ra}${dl(')')}³`)} + C`,
    'Slapové zjasnenie podľa Kumar, Ao &amp; Quataert (1995) v tvare Thompson et al. (2012), jediný model zjasnenia v projekte (core/orbit.py).'],
  sep: [`${ra} = ${fr('1 − e²', '1 + e cos ν')}`,
    'Vzdialenosť hviezd v jednotkách veľkej polosi: v periastre (ν = 0) je 1 − e, v apoastre 1 + e.'],
  kepler: [`E − e sin E = M,&nbsp;&nbsp; M = ${fr('2π (t − t<sub>p</sub>)', 'P')}`,
    'Keplerova rovnica, riešená Newtonovou metódou pre každý čas t.'],
  nu: [`tg ${fr('ν', '2')} = √${dl('[')}${fr('1 + e', '1 − e')}${dl(']')} · tg ${fr('E', '2')}`, 'Pravá anomália ν z excentrickej anomálie E.'],
  phase: [`φ = ${dl('[')}${fr('t − t₀', 'P')} + 0,5${dl(']')} mod 1 − 0,5`, 'Orbitálna fáza od −0,5 do 0,5; v 0 je maximum zjasnenia.'],
  chi2: [`χ² = Σ<sub>k</sub> ${dl('[')}${fr('F<sub>k</sub> − m<sub>k</sub>', 'σ<sub>k</sub>')}${dl(']')}²,&nbsp;&nbsp; |φ<sub>k</sub>| &lt; 0,1`,
    'Súčet štvorcov normovaných zvyškov v okne ±0,1 fázy; minimalizuje ho scipy least_squares, perióda je pevná.'],
  bins: [`F<sub>k</sub> = medián F v intervale k,&nbsp;&nbsp; σ<sub>k</sub> = 1,4826 · ${fr('MAD<sub>k</sub>', '√N<sub>k</sub>')}`,
    'Priemerný profil: 1001 intervalov fázy na obeh, teda ≈ 1 h; σ<sub>k</sub> je chyba mediánu z MAD.'],
};
const Sym = {
  dF: ['ΔF/F', 'relatívna zmena toku oproti pokojovej úrovni'],
  S: ['S', 'mierka amplitúdy zjasnenia; v našom modeli voľný parameter'],
  C: ['C', 'posun úrovne toku'],
  i: ['i', 'sklon dráhy: 0° = dráhu vidíme kolmo zhora, 90° = zboku'],
  nu: ['ν', 'pravá anomália: uhol hviezdy na dráhe meraný od periastra'],
  om: ['ω', 'argument periastra, natočenie dráhy v jej rovine (projekt píše sin²(ν − ω), niektoré práce (ν + ω))'],
  e: ['e', 'excentricita dráhy'],
  r: ['r, a', 'okamžitá vzdialenosť hviezd a veľká polos relatívnej dráhy'],
  r3: [fr('1', `${dl('(')}${ra}${dl(')')}³`), 'sila slapu v danom okamihu v jednotkách jej hodnoty pri r = a; v periastre KOI-54 ≈ 1200-krát väčšia ako v apoastre'],
  br: ['[1 − 3 sin²i sin²(ν − ω)]', 'ako sa jas slapom pretiahnutej hviezdy mení so smerom pohľadu: 1 pri pohľade kolmo na spojnicu hviezd, −2 pri pohľade pozdĺž nej; pri i = 5,5° je počas celého obehu medzi 0,972 a 1'],
  EM: ['E, M', 'excentrická a stredná anomália (M bez indexu nie je hmotnosť)'],
  tP: ['t, t<sub>p</sub>, P', 'čas, čas prechodu periastrom, orbitálna perióda'],
  t0: ['t₀', 'referenčný čas maxima zjasnenia (BJD)'],
  ph: ['φ', 'orbitálna fáza, 0 = maximum zjasnenia'],
  Fk: ['F<sub>k</sub>, m<sub>k</sub>', 'medián toku v k-tom intervale fázy a hodnota modelu v ňom'],
  sk: ['σ<sub>k</sub>', 'chyba mediánu v intervale k'],
  mad: ['MAD<sub>k</sub>, N<sub>k</sub>', 'medián absolútnych odchýlok od mediánu a počet bodov v intervale k; 1,4826 · MAD je pre gaussovský šum smerodajná odchýlka'],
  chi: ['χ²/ν', 'kvalita fitu na stupeň voľnosti; ≈ 1 = zvyšky na úrovni šumu'],
  dof: ['ν (v χ²/ν)', 'počet stupňov voľnosti: počet intervalov v okne mínus počet voľných parametrov (nie pravá anomália)'],
};
const H = {
  oc: {
    basis: ['Časy maxím zjasnení z Keplera (2009–2013) a TESS (2019–2024), zo surového toku SAP po odstránení driftu prístroja. Zákon, ktorý testujeme: konštantná perióda, teda lineárna efemerida. Perióda P a referenčný čas t₀ sú z lineárnej regresie len na časoch z Keplera; body TESS sú nezávislá kontrola predpovede o 6 až 11 rokov neskôr.'],
    formulas: [
      ['F(t) = a x² + b x + c,&nbsp;&nbsp; x = t − t<sub>m</sub>,&nbsp;&nbsp; |x| ≤ 0,4 d', 'Parabola cez body v okne ±0,4 d okolo vrcholu; okno sa presúva na nový vrchol, kým sa neposunie o menej ako 1 s, a musí byť pokryté dátami aspoň na 80 %.'],
      [`t<sub>max</sub> = t<sub>m</sub> − ${fr('b', '2a')}`, 'Nameraný čas maxima (O) je vrchol paraboly.'],
      ['C<sub>n</sub> = t₀ + n · P', 'Lineárna efemerida: vypočítaný čas n-tého zjasnenia.'],
      ['O − C = t<sub>max</sub> − (t₀ + n · P)', 'O − C: pozorovaný (observed) mínus vypočítaný (computed) čas maxima. Os y grafu, prepočítaná na hodiny.'],
      [`σ = √${dl('[')}${fr('Σ (O − C)²', 'N − 2')}${dl(']')}`, 'Neistota jedného času z rozptylu bodov Keplera okolo priamky; všetky body majú rovnakú váhu 1/σ, takže P a t₀ dáva metóda najmenších štvorcov a ich neistoty vychádzajú z tohto σ. Zahŕňa aj posun vrcholu slapovými osciláciami.'],
      [`σ<sub>pred</sub>(n) = √${dl('[')}${fr('σ²', 'N')} + (σ<sub>P</sub> · (n − ⟨n⟩))²${dl(']')}`, 'Neistota predpovede: chyba priamky v strede dát Keplera plus chyba periódy násobená počtom obehov odtiaľ.'],
    ],
    symbols: [
      ['F(t)', 'normovaný tok v okne okolo vrcholu'],
      ['a, b, c', 'koeficienty paraboly (a &lt; 0 pre maximum)'],
      ['t<sub>m</sub>, t<sub>max</sub>', 'stred okna a vrchol paraboly, čas v BJD (d)'],
      ['O, C', 'observed (nameraný) a computed (vypočítaný) čas maxima'],
      ['n', 'poradové číslo obehu od referenčného zjasnenia'],
      ['t₀, P', 'referenčný čas maxima (BJD) a orbitálna perióda (d) z fitu priamky'],
      ['N, ⟨n⟩', 'počet zjasnení Keplera vo fite a ich priemerné poradové číslo'],
      ['σ, σ<sub>P</sub>', 'neistota jedného času maxima a neistota periódy'],
      ['σ<sub>pred</sub>', 'neistota predpovedaného času n-tého zjasnenia'],
    ],
  },
  comb: {
    basis: ['Fotometria Keplera 2009–2013, surový tok SAP po odstránení driftu. Lombov–Scargleov periodogram (astropy) v pásme 0,005–2,3 d⁻¹ s krokom 1/(10 T). Fyzika: podľa Fourierovej vety má periodický signál spektrum len na násobkoch základnej frekvencie, a podľa druhého Keplerovho zákona je zjasnenie pri vysokej excentricite úzky impulz s mnohými harmonickými.'],
    formulas: [
      ['y(t) = A sin 2πft + B cos 2πft + c', 'Pre každú skúšobnú frekvenciu f fit sínusoidy metódou najmenších štvorcov.'],
      [`p(f) = 1 − ${fr('Σ (y − ŷ<sub>f</sub>)²', 'Σ (y − ȳ)²')}`, 'Výkon: podiel rozptylu, ktorý sínusoida s frekvenciou f vysvetlí (0 až 1); os y grafu.'],
      ['s(f) = Σ<sub>k = 1…20</sub> p(k f)', 'Súčet výkonu na prvých 20 násobkoch; perióda z hrebeňa je 1/f s najväčším s(f), skúšané periódy 20–100 d s krokom 10⁻⁶ d⁻¹ vo frekvencii.'],
      [`f<sub>orb</sub> = ${fr('1', 'P')},&nbsp;&nbsp; os x = ${fr('f', 'f<sub>orb</sub>')}`, 'Signál s periódou P má spektrum len na k · f<sub>orb</sub>, preto vrcholy na celých číslach.'],
      [`δf ≈ ${fr('1', 'T')}`, 'Frekvenčné rozlíšenie; pre štyri roky dát ≈ 0,0007 d⁻¹.'],
      [`f<sub>N</sub> = ${fr('1', '2Δt')} = 24,5 d⁻¹`, 'Nyquistova frekvencia pre kadenciu Δt = 29,4 min, ďaleko nad skúmaným pásmom.'],
      [`${fr('v<sub>peri</sub>', 'v<sub>apo</sub>')} = ${fr('1 + e', '1 − e')}`, 'Druhý Keplerov zákon: pri e ≈ 0,8 sa hviezdy v periastre pohybujú približne 10-krát rýchlejšie ako v apoastre; preto úzky impulz a dlhý hrebeň.'],
    ],
    symbols: [
      ['y, ŷ<sub>f</sub>, ȳ', 'tok, fitovaná sínusoida s frekvenciou f, priemer toku'],
      ['A, B, c', 'koeficienty sínusoidy a konštanta'],
      ['f, k', 'skúšobná frekvencia (d⁻¹) a poradie násobku'],
      ['p(f)', 'Lombov–Scargleov výkon (normovanie „standard“)'],
      ['s(f)', 'skóre hrebeňa: súčet výkonu na k f'],
      ['P, f<sub>orb</sub>', 'orbitálna perióda a orbitálna frekvencia'],
      ['T', 'dĺžka dát (d)'],
      ['δf, f<sub>N</sub>, Δt', 'rozlíšenie, Nyquistova frekvencia, kadencia meraní'],
      ['v<sub>peri</sub>, v<sub>apo</sub>', 'orbitálna rýchlosť v periastre a v apoastre'],
      ['e', 'excentricita dráhy'],
    ],
  },
  overlay: {
    basis: [
      'Dva grafy celého obehu (fáza −0,5 až 0,5), Kepler 2009–2013 a TESS 2019–2024; fázu dáva perióda P a t₀ z časovania O − C (len Kepler). <b>Pred filtrami</b>: surový tok SAP presne zo súborov, vynechané sú len prázdne body (NaN); každý obeh je vydelený mediánom svojej pokojovej časti. Bez masky kvality NASA, bez odstránenia odľahlých bodov, bez korekcie driftu, preto skoky medzi kvartálmi a drift zostávajú.',
      '<b>Po filtroch</b>: filtre F1–F4 modulu profilu (prázdne body; body so zlým príznakom kvality NASA; každý kvartál a sektor normovaný na svoju pokojovú úroveň; odľahlé jednotlivé body), potom je každý obeh v rámci jedného kvartálu či sektora vydelený parabolou cez svoje pokojové body, ako vo Welsh et al. 2011; úsek s menej ako 50 pokojovými bodmi sa vynechá. Oba grafy sú len ukážka celého obehu: amplitúdu počíta modul periódy z vrcholov parabol časovania na toku po odstránení driftu (core/data.py), nie z týchto grafov.',
    ],
    formulas: [
      Fm.phase,
      ['F<sub>pokoj</sub> = medián F pre 0,2 ≤ |φ| ≤ 0,4 v tom istom obehu', 'Pokojová úroveň obehu, ďaleko od zjasnenia: v grafe pred filtrami zo surového toku, pre amplitúdu z toku po odstránení driftu.'],
      [`y = ${dl('(')}${fr('F', 'F<sub>pokoj</sub>')} − 1${dl(')')} · 100 %`, 'Os y grafu pred filtrami: jasnosť nad pokojovou úrovňou obehu.'],
      [`F ← ${fr('F', 'F<sub>kv</sub>')}`, 'Filter F3: každý kvartál či sektor dopadá na iný čip CCD, preto sa delí mediánom svojho toku mimo zjasnení (|φ| ≥ 0,1); žiadny bod neubudne.'],
      [`|F<sub>i</sub> − F̃<sub>i</sub>| &gt; 5σ,&nbsp;&nbsp; σ = ${fr('σ<sub>MAD</sub>(d)', '√1,5')},&nbsp;&nbsp; d<sub>i</sub> = F<sub>i</sub> − ${fr('F<sub>i−1</sub> + F<sub>i+1</sub>', '2')}`, 'Filter F4: bod je odľahlý, ak leží ďalej ako 5σ od kĺzavého mediánu 5 bodov; σ je šum bod od bodu, na ktorý hladká krivka takmer nevplýva. Body v zjasnení (|φ| &lt; 0,1) sa nevyraďujú nikdy.'],
      ['q(t) = α (t − t<sub>n</sub>)² + β (t − t<sub>n</sub>) + γ,&nbsp;&nbsp; t<sub>n</sub> = t₀ + n P', 'Parabola metódou najmenších štvorcov cez pokojové body (|φ| ≥ 0,1) jedného obehu v jednom kvartáli či sektore; zjasnenie je maskované.'],
      [`y = ${dl('(')}${fr('F', 'q(t)')} − 1${dl(')')} · 100 %`, 'Os y grafu po filtroch: jasnosť nad pokojovou úrovňou obehu.'],
      [`F ← ${fr('F', 'p<sub>d</sub>(t)')}`, 'Len pre amplitúdu: tok delený polynómom fitovaným na súvislý úsek bez medzier &gt; 0,5 d; stupeň d = 0 pre úsek kratší ako 5 d, 1 pod 20 d, inak 3; body s |φ| &lt; 0,1 sa do fitu nezapočítavajú, aby polynóm zjasnenie nezjedol.'],
      [`A = F<sub>max</sub> − F<sub>pokoj</sub>,&nbsp;&nbsp; F<sub>max</sub> = c − ${fr('b²', '4a')}`, 'Amplitúda jedného zjasnenia: výška vrcholu paraboly z časovania nad pokojovou úrovňou.'],
      ['A<sub>Kepler</sub> = medián A,&nbsp;&nbsp; rozptyl = 1,4826 · medián |A − medián A|', 'Hlavné číslo a rozptyl medzi zjasneniami; medián a MAD, aby jedno zle opravené zjasnenie nerozhodlo.'],
    ],
    symbols: [
      ['F', 'tok SAP po predchádzajúcich krokoch'],
      Sym.ph, Sym.t0,
      ['P', 'orbitálna perióda z časovania O − C'],
      ['n, t<sub>n</sub>', 'poradové číslo obehu a očakávaný čas jeho maxima'],
      ['F<sub>pokoj</sub>', 'pokojová úroveň jedného obehu'],
      ['y', 'jasnosť nad pokojovou úrovňou v percentách'],
      ['F<sub>kv</sub>', 'medián toku kvartálu či sektora mimo zjasnení'],
      ['F̃<sub>i</sub>', 'kĺzavý medián 5 susedných bodov'],
      ['d<sub>i</sub>', 'odchýlka bodu od priemeru jeho dvoch susedov; pre čistý šum je jej smerodajná odchýlka σ√1,5'],
      ['σ, σ<sub>MAD</sub>', 'šum bod od bodu; robustná smerodajná odchýlka, 1,4826 · MAD'],
      ['q(t); α, β, γ', 'parabola pokojovej úrovne jedného obehu a jej koeficienty'],
      ['p<sub>d</sub>(t), d', 'polynóm driftu a jeho stupeň'],
      ['a, b, c', 'koeficienty paraboly cez vrchol (okno ±0,4 d)'],
      ['F<sub>max</sub>, A', 'výška vrcholu paraboly a amplitúda zjasnenia'],
      ['MAD', 'medián absolútnych odchýlok od mediánu; 1,4826 · MAD je pre gaussovský šum smerodajná odchýlka'],
    ],
  },
  lc: {
    basis: ['Surový tok SAP z Keplera (2009–2013) a TESS (2019–2024) po odstránení driftu, normovaný na pokojovú úroveň 1. Zjasnenie je aspoň 3 body za sebou nad 3σ, do 1 dňa od očakávaného času; z každého obehu sa berie najvyšší kandidát. Zmerané je, ak okno paraboly ±0,4 d pokrývajú dáta aspoň na 80 % a v tom istom obehu je pokojová úroveň; inak je sivé.'],
    formulas: [
      [`z = ${fr('F − medián F', 'σ<sub>MAD</sub>')}`, 'Koľko sigma leží bod nad typickou úrovňou; kandidát potrebuje z &gt; 3 v 3 bodoch za sebou.'],
      ['σ<sub>MAD</sub> = 1,4826 · medián |F − medián F|', 'Robustný šum: zjasnenia ho takmer neovplyvnia, na rozdiel od smerodajnej odchýlky.'],
      ['|t − (t₀ + n P)| &lt; 1 d', 'Kandidát musí ležať blízko očakávaného času n-tého zjasnenia.'],
      ['BKJD = BJD − 2 454 833,&nbsp;&nbsp; BTJD = BJD − 2 457 000', 'Časové škály Keplera a TESS; spoločná os je BJD.'],
    ],
    symbols: [
      ['F', 'normovaný tok'],
      ['z', 'odchýlka bodu od mediánu v jednotkách šumu'],
      ['σ<sub>MAD</sub>', 'robustný odhad šumu z mediánu absolútnych odchýlok'],
      ['t, t₀, n, P', 'čas (BJD), referenčné zjasnenie, poradové číslo obehu, perióda'],
      ['BJD', 'barycentrický juliánsky dátum: čas príchodu svetla do ťažiska Slnečnej sústavy'],
    ],
  },
  profile: {
    basis: [
      'Kepler 2009–2013, surový tok SAP: vyradené body s príznakom zlej kvality, kvartály normované na medián mimo zjasnení, odľahlé body (&gt; 5σ od kĺzavého mediánu) vyradené; okolo každého zjasnenia priamka cez úroveň 4,2–6,3 d pred a po vrchole. Zjasnenia, ktoré prešli filtrami, sa poskladajú podľa fázy do priemerného profilu.',
      'Naň fitujeme slapový model Kumar et al. (1995) metódou najmenších štvorcov v okne ±0,1 fázy. Voľné sú t<sub>p</sub>, e, ω, S, C; sklon je pevne 5,5° (prečo, vysvetľuje ? pri kontrole sklonu v závere časti).',
    ],
    formulas: [Fm.phase, Fm.bins, Fm.model, Fm.sep, Fm.kepler, Fm.nu, Fm.chi2],
    symbols: [Sym.ph, Sym.t0, Sym.Fk, Sym.sk, Sym.mad, Sym.dF, Sym.S, Sym.C, Sym.i, Sym.nu, Sym.om, Sym.e, Sym.r, Sym.r3, Sym.br, Sym.EM, Sym.tP],
  },
  chi2: {
    basis: ['Ten istý priemerný profil (mediány v 1-h intervaloch) a ten istý model ako pri priemernom zjasnení. Pre každé e z mriežky 0,70; 0,72; …; 0,90 fit nájde najlepšie ostatné parametre; graf ukazuje kvalitu najlepšieho fitu. Modrá krivka má sklon pevne 5,5°, zelená voľný. Ako sklon súvisí s tvarom a s katalógom, vysvetľuje ? pri kontrole sklonu v závere časti.'],
    formulas: [
      Fm.chi2,
      ['ν = N − p', 'Počet stupňov voľnosti: N intervalov v okne mínus p voľných parametrov (pri pevnom e a i štyri: t<sub>p</sub>, ω, S, C; pri voľnom i päť).'],
      ['χ²/ν ≈ 900&nbsp;&nbsp;⇒&nbsp;&nbsp;zvyšky ≈ √900 σ = 30 σ', 'Zvyšky sú slapové vlnenie ≈ 0,1 %, ktoré model neobsahuje; preto rozhoduje tvar krivky, nie jej absolútna výška.'],
      ['σ<sub>e</sub> = √(σ<sub>boot</sub>² + σ<sub>okno</sub>² + σ<sub>vlnenie</sub>²) = √(0,002² + 0,001² + 0,02²) ≈ 0,02', 'Neistota e: bootstrap cez zjasnenia, voľba okna ±0,1 oproti ±0,05 fázy a vplyv slapového vlnenia odhadnutý na syntetických dátach.'],
    ],
    symbols: [
      ['χ²', 'súčet štvorcov normovaných zvyškov'], Sym.Fk, Sym.sk, Sym.ph,
      ['ν, N, p', 'stupne voľnosti, počet intervalov fázy v okne, počet voľných parametrov (tu ν nie je pravá anomália)'],
      ['t<sub>p</sub>, ω, S, C', 'čas periastra, argument periastra, mierka amplitúdy, posun úrovne'],
      Sym.e, Sym.i,
      ['σ<sub>e</sub>', 'celková neistota excentricity'],
      ['σ<sub>boot</sub>', 'rozptyl e pri náhodnom výbere zjasnení s opakovaním (100 opakovaní)'],
      ['σ<sub>okno</sub>', 'zmena e pri fite len jadra, ±0,05 fázy'],
      ['σ<sub>vlnenie</sub>', 'systematická chyba e zo slapového vlnenia, ktoré je v každom zjasnení rovnaké a bootstrap ho nevidí'],
    ],
  },
  spectrum: {
    basis: ['Kepler 2009–2013, surový tok SAP s filtrami modulu profilu a odstráneným driftom. Zjasnenie je odčítané hladkým modelom (core/orbit.py; i = 5,5° a ω = 0° pevne, e, t<sub>p</sub>, S, C voľné), nie fázovou šablónou: tá by spolu so zjasnením odstránila aj oscilácie, ktoré ležia presne na harmonických obehu. Zo zvyšku amplitúdové spektrum (Lomb–Scargle); módy hľadá postupné odčítavanie sínusoid (prewhitening), kým S/N neklesne pod 4, potom sa všetky fitujú naraz.'],
    formulas: [
      ['A(f) = √(2 p(f) · var y)', 'Amplitúda z Lombovho–Scargleovho výkonu p: sínusoida s amplitúdou A má rozptyl A²/2.'],
      ['y(t) = Σ<sub>k</sub> [a<sub>k</sub> sin x<sub>k</sub> + b<sub>k</sub> cos x<sub>k</sub>],&nbsp;&nbsp; x<sub>k</sub> = 2π f<sub>k</sub> (t − t<sub>mid</sub>)', 'Model všetkých módov naraz; amplitúda módu A<sub>k</sub> = √(a<sub>k</sub>² + b<sub>k</sub>²).'],
      [`n = ${fr('f', 'f<sub>orb</sub>')},&nbsp;&nbsp; f<sub>orb</sub> = ${fr('1', 'P')}`, 'Os x: číslo harmonickej orbitálnej frekvencie.'],
      [`|n − round(n)| &lt; ${fr('1', 'T f<sub>orb</sub>')}`, 'Presná harmonická: od celého čísla je bližšie, než dokáže rozlíšiť dĺžka dát T.'],
      [`S/N = ${fr('A<sub>k</sub>', 'Ā(f<sub>k</sub>)')}`, 'Šum Ā je priemerná amplitúda spektra v pásme ±1 d⁻¹ po odčítaní všetkých módov; počítame módy so S/N ≥ 7 a n ≥ 30.'],
      ['1 ppm = 10⁻⁶ toku', 'Jednotka osi y.'],
    ],
    symbols: [
      ['y', 'tok po odčítaní modelu zjasnenia'],
      ['p(f), A(f)', 'Lombov–Scargleov výkon a amplitúda pri frekvencii f'],
      ['f<sub>k</sub>, a<sub>k</sub>, b<sub>k</sub>, A<sub>k</sub>', 'frekvencia, koeficienty a amplitúda k-teho módu'],
      ['t<sub>mid</sub>', 'stred dát; fáza sa meria od neho, aby malá zmena f nerozkývala fázu na okraji'],
      ['n', 'frekvencia v násobkoch orbitálnej; celé číslo = harmonická'],
      ['P, f<sub>orb</sub>, T', 'orbitálna perióda, orbitálna frekvencia, dĺžka dát'],
      ['Ā(f)', 'lokálny šum spektra'],
      ['S/N', 'pomer signálu k šumu'],
    ],
  },
  beats: {
    basis: ['Tri obehy Keplera: tok po odčítaní modelu zjasnenia a všetkých módov okrem dvoch najsilnejších (90. a 91. harmonická), súčet týchto dvoch fitovaných sínusoid a jeho obálka. Fyzika: dva kmity s blízkymi frekvenciami sa striedavo sčítajú a rušia (zázneje).'],
    formulas: [
      ['y₂(t) = A₁ sin(2πf₁t′ + φ₁) + A₂ sin(2πf₂t′ + φ₂),&nbsp;&nbsp; t′ = t − t<sub>mid</sub>', 'Súčet dvoch módov (tenká čiara).'],
      ['A(t) = √[A₁² + A₂² + 2A₁A₂ cos Δφ(t)]', 'Obálka: okamžitý rozkmit súčtu.'],
      ['Δφ(t) = 2π (f₂ − f₁) t′ + φ₂ − φ₁', 'Fázový rozdiel módov rastie lineárne; obálka má maximum pri Δφ = 0.'],
      [`P<sub>zázn</sub> = ${fr('1', 'f₂ − f₁')}`, 'Perióda záznejov; pre susedné presné harmonické je f₂ − f₁ = f<sub>orb</sub>, a teda P<sub>zázn</sub> = P<sub>orb</sub>.'],
      ['rozkmit = 2 (A₁ + A₂)', 'Od hrebeňa po dolinu, keď sú módy vo fáze: s A₁ ≈ 289 ppm a A₂ ≈ 225 ppm je to ≈ 0,1 % toku.'],
    ],
    symbols: [
      ['f₁, f₂', 'frekvencie 90. a 91. harmonickej'],
      ['A₁, A₂', 'ich amplitúdy, A = √(a² + b²) z fitu'],
      ['φ₁, φ₂', 'ich fázy, φ = atan2(b, a)'],
      ['t′, t<sub>mid</sub>', 'čas od stredu dát'],
      ['Δφ', 'fázový rozdiel dvoch módov'],
      ['P<sub>zázn</sub>, P<sub>orb</sub>, f<sub>orb</sub>', 'perióda záznejov, orbitálna perióda a frekvencia'],
      ['ppm', 'milióntina toku'],
    ],
  },
};
// the inclination check: the most asked-about number of the page, so its dialog is the full argument
const HELP_I = {
  basis: [
    'Sklon i je uhol medzi rovinou dráhy a rovinou oblohy: 0° znamená, že dráhu vidíme kolmo zhora, 90° zboku. Katalógových 5,50° ± 0,10° (Welsh et al. 2011) pochádza z jedného fyzikálneho modelu sústavy (ELC), fitovaného naraz na svetelnú krivku Keplera a na radiálne rýchlosti oboch hviezd. Výšku zjasnenia v ňom určuje fyzika (hmotnosti, polomery, teploty, vzájomné ožarovanie), nie voľný parameter.',
    '<b>Prečo náš fit dáva 26°.</b> Náš model (Kumar et al. 1995, core/orbit.py) má amplitúdu S voľnú a sklon v ňom vystupuje iba v zátvorke [1 − 3 sin²i sin²(ν − ω)]. Sken so sklonom pevne nastaveným a ostatnými parametrami voľnými dal χ²/ν = 925,9 (i = 5,5°), 924,4 (10°), 927,2 (15°), 920,5 (20°), 905,0 (26°) a 941,3 (30°): rozdiely do 4 %, bez monotónneho trendu. Fit s voľným sklonom skončil pri i = 26°, e = 0,77, χ²/ν ≈ 910, prakticky rovnako ako pri pevných 26° (ploché a zvlnené dno, iný počet voľných parametrov). χ²/ν ≈ 900 znamená zvyšky ≈ 30-krát väčšie ako šum mediánov: je to slapové vlnenie ≈ 0,1 % (90. a 91. harmonická, časť 04), ktoré model neobsahuje a ktoré fit „dolaďuje“ sklonom. Formálna neistota ±1,8° preto nemá význam.',
    '<b>Po odčítaní pulzácií: i ≲ 20°.</b> V experimente (notebooks/D/inclination_ripple.py) sme od toku odčítali 20 najsilnejších slapových módov: sínusoidy s frekvenciami z časti 04 fitované len mimo zjasnení. Ten istý fit potom dáva χ²/ν ≈ 15–17 namiesto ≈ 900 a sklon i ≥ 20° je vylúčený vo všetkých variantoch (škálované Δχ² = 66 pri 20°, 574 pri 26°). Voľný fit teraz preferuje i ≈ 10–14° (13,7° ± 3,4° v okne ±0,1 fázy, 10,2° ± 2,0° v okne ±0,05), no hodnota sa posúva s oknom fitu a zvyšný nesúlad je hladký rozdiel tvaru jednoduchého modelu (bez ožarovania). Zo svetelnej krivky preto tvrdíme len hornú hranicu i ≲ 20°; katalógových 5,5° jednoduchý model mierne nepreferuje, ale nevylučuje. Excentricita pri i = 5,5° sa nezmenila (0,818 → 0,816), pri voľnom sklone sa posunula z 0,766 na 0,805.',
    '<b>Spektroskopická cesta.</b> Z polamplitúd radiálnych rýchlostí K₁, K₂ a tretieho Keplerovho zákona vychádza sin³i (vzorce nižšie). Náš prepočet (notebooks/D/inclination_from_rv.py, Monte Carlo cez neistoty) z fitu samotných rýchlostí vo Welsh et al. 2011, tab. 2: K₁ = 9,16 ± 0,10 km/s, K₂ = 8,85 ± 0,10 km/s, e = 0,8315 ± 0,0032, s ich hmotnosťami M₁ = 2,33 ± 0,10 M☉ a M₂ = 2,39 ± 0,12 M☉ dáva <b>i = 5,58° ± 0,09°</b> (katalóg 5,50° ± 0,10°).',
    '<b>Výhrada.</b> Hmotnosti pochádzajú zo spoločného fitu svetelnej krivky a rýchlostí vo Welsh et al., v ktorom bol sklon voľný; je to teda kontrola konzistencie, nie nezávislé meranie. Citlivosť na hmotnosti je malá: i ∝ (M₁ + M₂)<sup>−1/3</sup>, takže chyba hmotností 3 % posunie sklon len o ≈ 1 %. Pre ďalšie výsledky sklon fixujeme na 5,5° a meriame e = 0,82 ± 0,02.',
  ],
  formulas: [
    [Fm.model[0], Fm.model[1] + ' Sklon vstupuje iba v zátvorke.'],
    Fm.sep, Fm.kepler, Fm.nu,
    [`ε ∝ ${fr('M₂', 'M₁')} · ${dl('(')}${fr('R₁', 'r')}${dl(')')}³`, 'Relatívne slapové pretiahnutie hviezdy klesá s treťou mocninou vzdialenosti; preto je v modeli faktor 1/(r/a)³.'],
    [`${dl('(')}${fr('r<sub>apo</sub>', 'r<sub>peri</sub>')}${dl(')')}³ = ${dl('[')}${fr('1 + e', '1 − e')}${dl(']')}³ ≈ 1200`, 'Pri e = 0,83 je slap v periastre ≈ 1200-krát silnejší ako v apoastre; zjasnenie preto prichádza len okolo periastra.'],
    ['1 − 3 sin²i · sin²(ν − ω) = 1 − 3 cos²ψ = −2 P₂(cos ψ),&nbsp;&nbsp; cos ψ = sin i · sin(ν − ω)', 'Zátvorka je uhlová závislosť kvadrupólovej (l = 2) slapovej deformácie: pri pohľade kolmo na spojnicu hviezd (ψ = 90°) je 1, pri pohľade pozdĺž nej (ψ = 0°) je −2.'],
    ['i = 5,5°: sin²i = 0,0092,&nbsp; 3 sin²i = 0,028&nbsp;&nbsp;⇒&nbsp;&nbsp;0,972 ≤ [ … ] ≤ 1', 'Zátvorka mení tvar zjasnenia najviac o 3 %, a keďže amplitúdu S fit prispôsobí voľne, sklon sa v tvare takmer neprejaví.'],
    [`χ²/ν = ${fr('1', 'ν')} Σ<sub>k</sub> ${dl('[')}${fr('F<sub>k</sub> − m<sub>k</sub>', 'σ<sub>k</sub>')}${dl(']')}²`, 'Kvalita fitu na stupeň voľnosti; ≈ 900 znamená typický zvyšok ≈ √900 = 30 σ<sub>k</sub>, po odčítaní pulzácií ≈ 15–17.'],
    [`a³ = ${fr('G (M₁ + M₂) P²', '4π²')}`, 'Tretí Keplerov zákon pre relatívnu dráhu.'],
    [`K₁ + K₂ = ${fr('2π a sin i', 'P √(1 − e²)')}`, 'Súčet polamplitúd radiálnych rýchlostí; spektroskopia vidí len priemet rýchlosti do zorného lúča, preto sin i.'],
    [`sin³i = ${fr('P (K₁ + K₂)³ (1 − e²)<sup>3/2</sup>', '2π G (M₁ + M₂)')}`, 'Spojením oboch vzťahov; s hodnotami Welsh et al. vychádza i = 5,58° ± 0,09°.'],
    ['i ∝ (M₁ + M₂)<sup>−1/3</sup>&nbsp;&nbsp; (pri malom i je sin i ≈ i)', 'Chyba súčtu hmotností 3 % mení sklon len o ≈ 1 %.'],
  ],
  symbols: [
    Sym.i, Sym.dF, ['S', 'mierka amplitúdy zjasnenia; v našom modeli voľný parameter, v modeli Welsh et al. ju určuje fyzika sústavy'],
    Sym.C, Sym.nu, Sym.om, Sym.e, Sym.r, Sym.r3, Sym.br,
    ['ψ', 'uhol medzi zorným lúčom a spojnicou hviezd'],
    ['P₂(x)', `Legendrov polynóm 2. stupňa, ${fr('3x² − 1', '2')} (nie perióda)`],
    Sym.EM, Sym.tP,
    ['ε', 'relatívne slapové pretiahnutie hviezdy'],
    ['M₁, M₂, R₁', 'hmotnosti hviezd a polomer deformovanej hviezdy'],
    ['r<sub>peri</sub>, r<sub>apo</sub>', 'vzdialenosť hviezd v periastre a v apoastre'],
    Sym.Fk, Sym.sk, Sym.dof,
    ['Δχ² (škálované)', 'rozdiel χ² oproti najlepšiemu fitu delený χ²/ν najlepšieho fitu s pevným sklonom'],
    ['K₁, K₂', 'polamplitúdy radiálnych rýchlostí hviezd (km/s)'],
    ['G, M☉', 'gravitačná konštanta, hmotnosť Slnka'],
  ],
};

export const ACTS = [
  {
    id: 'period', module: 'period', n: '01',
    question: 'Je tu perióda?', title: ['Periodicita', 'Jeden úder každých 41,8 dňa'],
    hero: { key: 'period', err: 'period_err' },
    numbers: ['t0', 'period_periodogram', 'n_brightenings', 'tess_oc_median'],
    checks: /period/i,
    explain: true,
    figures: [
      { id: 'period-4', help: H.oc, keywords: ['o − c', 'o-c', 'observed − computed'], text: {
        see: 'Pre každé zjasnenie rozdiel O − C medzi nameraným časom maxima (O, observed) a časom, ktorý predpovedá lineárna efemerida t₀ + n·P (C, computed), v hodinách; n je poradové číslo obehu. Modré body sú Kepler (2009–2013), oranžové TESS (2019–2024).',
        how: 'Čas maxima každého zjasnenia určuje fit paraboly na body v okne ±0,4 dňa okolo vrcholu, opakovaný, kým sa vrchol neposunie o menej ako 1 s. Periódu P a referenčný čas t₀ dáva lineárna regresia časov z Keplera; neistota jedného času je rozptyl bodov okolo priamky, takže zahŕňa aj posun vrcholu slapovými osciláciami. Body TESS sa do fitu nezapočítavajú.',
        means: 'Body Keplera ležia okolo nuly bez trendu a bez zakrivenia: P = {period} ± {period_err}. Nenulový sklon by znamenal chybnú periódu, zakrivenie jej zmenu v čase. Zjasnenia z TESS (2019–2024, 6 až 11 rokov po Kepleri) prišli v mediáne {tess_oc_median} od predpovede, ktorej neistota je pri najneskoršom z nich {tess_prediction_err}; jednotlivé body TESS sa od predpovede odchyľujú viac ako body Keplera, hoci formálna chyba ich paraboly je podobná (príčinu sme samostatne neoverovali). Perióda je teda za 15 rokov konštantná v rámci presnosti merania.' } },
      { id: 'period-2', help: H.comb, keywords: ['comb', 'whole multiples'], text: {
        see: 'Lombov–Scargleov periodogram fotometrie Keplera: výkon (podiel rozptylu, ktorý vysvetlí sínusoida danej frekvencie) v závislosti od frekvencie v násobkoch orbitálnej frekvencie f_orb = 1/P. Vrcholy ležia presne na celých číslach 1, 2, 3, …',
        how: 'Lombov–Scargleov periodogram je Fourierova analýza pre nerovnomerne vzorkované dáta: pre každú skúšobnú frekvenciu fituje sínusoidu metódou najmenších štvorcov. Periódu dáva rozostup hrebeňa, nie jeden vrchol: pre každú skúšobnú frekvenciu f sčítame výkon na f, 2f, …, 20f a vyberieme f s najväčším súčtom. Kadencia Keplera 29,4 min dáva Nyquistovu frekvenciu 24,5 cyklu za deň, ďaleko nad skúmaným pásmom; štyri roky dát určujú rozlíšenie približne 0,0007 cyklu za deň.',
        means: 'Podľa Fourierovej vety má periodický signál s periódou P spektrum len na frekvenciách k/P, preto hrebeň. Úzky impulz potrebuje mnoho harmonických s pomaly klesajúcou amplitúdou: čím užší impulz, tým dlhší hrebeň. Impulz je úzky pre druhý Keplerov zákon: pri e ≈ 0,8 sa hviezdy v periastre pohybujú približne 10-krát rýchlejšie ako v apoastre, (1 + e)/(1 − e). Nezávislá perióda z hrebeňa, {period_periodogram}, sa v rámci rozlíšenia periodogramu zhoduje s časovaním O − C.' } },
    ],
  },
  {
    id: 'amplitude', module: 'period', n: '02',
    question: 'O koľko sa zjasní?', title: ['Amplitúda', 'Sedem tisícin jasnosti'],
    hero: { key: 'amplitude', err: 'amplitude_scatter', errLabel: 'rozptyl medzi jednotlivými údermi' },
    numbers: ['amplitude_kepler', 'amplitude_tess', 'amplitude_scatter'],
    checks: /amplitude|bright/i,
    explain: false,
    figures: [
      { id: 'period-6', help: H.overlay, keywords: ['before the filters'], toggle: { group: 'overlay', label: 'Pred filtrami' }, text: {
        see: 'Celý obeh, fáza od −0,5 do 0,5 (1 = celý obeh, 41,8 dňa; 0 = maximum zjasnenia): všetky obehy cez seba, PRED akýmkoľvek čistením, surový tok SAP presne tak, ako je v súboroch. Číslo v legende je počet obehov.',
        how: 'Vynechané sú len prázdne body (NaN), ktoré sa nedajú nakresliť; každý obeh je vydelený mediánom svojej pokojovej časti (0,2 ≤ |fáza| ≤ 0,4), aby všetky ležali pri nule. Bez masky kvality NASA, bez odstránenia odľahlých bodov, bez korekcie driftu: skoky medzi kvartálmi a sektormi aj pomalý drift prístroja zostávajú. Medzery v pásoch sú skutočné medzery v dátach: Kepler má 53 prerušení dlhších ako 0,5 dňa (mesačný prenos dát na Zem, otočenie medzi kvartálmi, bezpečnostný režim; najdlhšie 15,8 dňa), spolu 7,5 % času; kvartály Q0, Q1 a Q17 trvajú len 10, 34 a 32 dní. Obeh (41,8 dňa) na hranici kvartálov sa rozdelí na dva kusy s rôznou úrovňou. Sektor TESS trvá 26–28 dní, menej ako obeh, takže každý oranžový pás pokrýva najviac dve tretiny obehu. Body sú pre prehľadnosť zriedené (každý k-ty), preto pásy vyzerajú bodkovane.',
        means: 'Zjasnenie pri fáze 0 je viditeľné už v surových dátach, ale obehy sa rozpadajú na pásy posunuté o 1–5 %: hviezda dopadá každý kvartál na iný čip CCD a úroveň surového toku SAP medzi kvartálmi skáče (napríklad Q3 o 5,9 % nad mediánom, Q17 o 3,4 % pod ním), čo je 3- až 7-krát viac ako samotné zjasnenie (0,7 %). Preto sa žiadne číslo neberie z tohto grafu; porovnajte ho s ďalším grafom po filtroch.' } },
      { id: 'period-5', help: H.overlay, keywords: ['after the filters', 'overlaid'], toggle: { group: 'overlay', label: 'Po filtroch' }, text: {
        see: 'Tie isté obehy PO filtroch, celý obeh od −0,5 do 0,5 fázy: Kepler (modré) a TESS (oranžové), číslo v legende je počet obehov. Os y je jasnosť nad pokojovou úrovňou v percentách.',
        how: 'Filtre F1–F4 modulu profilu: prázdne body, body so zlým príznakom kvality NASA, každý kvartál a sektor normovaný na svoju pokojovú úroveň, odľahlé jednotlivé body. Potom je každý obeh v rámci jedného kvartálu či sektora vydelený parabolou fitovanou na jeho pokojové body (|fáza| ≥ 0,1, zjasnenie maskované), ako vo Welsh et al. 2011; úsek s príliš málo pokojovými bodmi sa vynechá. Graf je len ukážkou celého obehu; amplitúda v tejto časti sa meria inak: výška vrcholu paraboly (±0,4 d) nad mediánom pokojovej časti 0,2–0,4 fázy, na toku po odstránení driftu polynómom (core/data.py).',
        means: 'Celé zjasnenie sa zmestí do ±0,1 fázy (±4 dni, pätina obehu; na okraji je model pod 1 % výšky vrcholu), väčšina do ±0,05 fázy; zvyšných 33 dní je hviezda v pokoji. Zjasnenia sa prekrývajú: tvar a výška sa od obehu k obehu takmer nemenia, amplitúda {amplitude_kepler}, rozptyl medzi zjasneniami {amplitude_scatter}. Vrchol TESS je nižší, {amplitude_tess}, hoci obe misie spracúvame rovnako zo surového toku SAP a svetlo susedných hviezd vo väčších pixeloch TESS uberá len 1–2 %; pravdepodobná príčina je červenšie pásmo TESS (600–1000 nm), kde jas horúcej hviezdy relatívne slabšie reaguje na zmenu teploty (samostatne sme ju neoverovali). Pravidelné vlnenie mimo maxima, približne 90 vĺn za obeh (v Kepleri ho vidno ako zhrubnutie pásu), je 90. a 91. harmonická orbitálnej frekvencie: slapové oscilácie z časti 04.' } },
      { id: 'period-1', help: H.lc, keywords: ['light curve with'], text: {
        see: 'Celá svetelná krivka s nájdenými zjasneniami; sivé sú vyradené, lebo na maximum pripadla medzera v dátach.',
        means: 'Výber je transparentný: vidno, ktoré zjasnenia vstupujú do merania a prečo niektoré nie.' } },
    ],
  },
  {
    id: 'profile', module: 'profile', n: '03',
    question: 'Ako vyzerá úder a prečo?', title: ['Profil', 'Tvar prezrádza dráhu'],
    hero: { key: 'e' },
    numbers: ['i', 'omega', 'fwhm', 'rise_time', 'decay_time', 'asymmetry', 'periastron_distance_rstar'],
    checks: /.*/,
    explain: true,
    figures: [
      { id: 'profile-3', help: H.profile, keywords: ['priemerné zjasnenie', 'average'], text: {
        see: 'Celý obeh, fáza od −0,5 do 0,5 (1 = 41,8 dňa, 0 = maximum): merania Keplera zo všetkých obehov poskladané cez seba (modré body, každé 6.), ich medián v 1001 intervaloch na obeh, teda po približne 1 h (zelená), a fit slapového modelu Kumar et al. (1995) so sklonom pevne 5,5° (biela čiara).',
        how: 'Na zobrazenie celého obehu (37 obehov): filtre F1–F4 a potom každý obeh v rámci kvartálu vydelený parabolou cez jeho pokojovú časť (|fáza| ≥ 0,1), ako vo Welsh et al. 2011. Fit a všetky čísla však používajú len okná zjasnení: zo surového toku SAP sme odstránili prázdne body a body s príznakom zlej kvality, kvartály normovali na medián mimo zjasnení a mimo zjasnení vyradili odľahlé body (> 5σ od kĺzavého mediánu). Okolo každého zjasnenia priamka cez úroveň 4,2–6,3 dňa pred a po vrchole odstránila drift prístroja. Z 33 zjasnení Keplera ostalo 29: štyrom chýbajú dáta (pokrytie pod 50 %) v jednom z bočných pásov 4,2–6,3 dňa alebo v jadre ±20 h okolo vrcholu, alebo ležia na hranici dvoch kvartálov, kde sa úroveň môže skokovo meniť. Modul periódy ich má 32, lebo na čas maxima mu stačí okolie vrcholu ±0,4 dňa pokryté aspoň na 80 % a pokojová úroveň z toho istého obehu.',
        means: 'Model opisuje tvar zjasnenia a dáva e = {e}; šírka v polovici výšky {fwhm}, nárast {rise_time}, pokles {decay_time} (merané na hladkom modeli, lebo vlnenie ≈ 0,1 % posúva priesečníky úrovní v dátach), teda takmer symetrický profil, aký sa očakáva pri pohľade takmer kolmo na dráhu. Zvyškové vlnenie s periódou P/90 ≈ 11 h model zámerne neobsahuje: sú to slapové oscilácie (časť 04).' } },
      { id: 'profile-5', help: H.chi2, keywords: ['χ²', 'chi', 'určuje e'], text: {
        see: 'Pre každú pevne zvolenú excentricitu e (os x) fit našiel najlepšie ostatné parametre; os y je kvalita fitu χ²/ν (menej = lepšie). Modrá krivka: sklon pevne na katalógových 5,5°; zelená: sklon voľný.',
        how: 'Slapový model Kumar et al. (1995) fitujeme metódou najmenších štvorcov na priemerný profil (mediány v 1-h intervaloch) v okne ±0,1 fázy; voľné sú čas periastra, ω, amplitúda a úroveň, pri zelenej krivke aj sklon i. Hlavný fit štartuje zámerne z e = 0,7, nie z katalógových 0,83, aby výsledok nebol navádzaný. Neistota ±0,02 je kvadratický súčet bootstrapu cez zjasnenia (0,002), voľby okna fitu ±0,1 oproti ±0,05 fázy (0,001) a vplyvu slapového vlnenia (0,02, odhad zo syntetických dát s dvojnásobným vlnením).',
        means: 'Pri pevnom sklone má krivka úzke minimum pri e = {e}: excentricitu určuje samotná svetelná krivka. Welsh et al. (2011) majú zo samotných radiálnych rýchlostí e = 0,8315 ± 0,0032 a zo spoločného fitu rýchlostí a fotometrie 0,8335 ± 0,0005; náš výsledok sa s oboma zhoduje v rámci našej neistoty ±0,02. Pri voľnom sklone je dno ploché od 0,76 do 0,84 (χ²/ν najviac o 5 % nad minimom): sklon a excentricita sa navzájom zastupujú, preto sklon fixujeme na katalógovú hodnotu.' } },
    ],
  },
  {
    id: 'tides', module: 'tides', n: '04',
    question: 'A to zvonenie?', title: ['Slapy', 'Hviezdy, ktoré zvonia do rytmu'],
    hero: { key: 'f1_harmonic' },
    numbers: ['f2_harmonic', 'f1', 'f2', 'beat_period', 'beat_amplitude', 'n_modes', 'n_harmonic'],
    checks: /.*/,
    explain: true,
    figures: [
      { id: 'tides-1', help: H.spectrum, keywords: ['oscillations after removing', 'amplitude spectrum'], text: {
        see: 'Amplitúdové spektrum po odčítaní modelu zjasnenia, frekvencia v násobkoch orbitálnej frekvencie.',
        means: 'Dominantné módy ležia presne na 90. a 91. harmonickej ({f1_harmonic} a {f2_harmonic}). Vlastné pulzácie hviezdy nemajú dôvod padnúť na celočíselné násobky orbitálnej frekvencie: ide o slapmi budené oscilácie. Z {n_modes} módov so S/N\u00a0≥\u00a07 je {n_harmonic} presných harmonických.' } },
      { id: 'tides-3', help: H.beats, keywords: ['beats'], text: {
        see: 'Súčet 90. a 91. harmonickej v čase a jeho obálka.',
        means: 'Frekvencie sa líšia presne o jednu orbitálnu frekvenciu, preto sa zázneje opakujú s periódou {beat_period}, takmer rovnou orbitálnej perióde, s rozkmitom {beat_amplitude}.' } },
    ],
  },
];

// Display names and decimals for number keys. Missing keys get a readable default.
export const LABELS = {
  period: 'Orbitálna perióda', period_err: 'Neistota periódy', t0: 'Referenčné zjasnenie, t0',
  period_periodogram: 'Perióda z periodogramu', n_brightenings: 'Zjasnenia z Keplera', n_brightenings_tess: 'Zjasnenia z TESS',
  tess_oc_median: 'TESS: odchýlka od predpovede (medián)', tess_prediction_err: 'Neistota predpovede pre TESS',
  amplitude: 'Amplitúda zjasnenia', amplitude_scatter: 'Rozptyl medzi údermi',
  amplitude_kepler: 'Kepler', amplitude_tess: 'TESS',
  e: 'Excentricita e', i: 'Sklon dráhy i', omega: 'Argument periastra ω', fwhm: 'Šírka v polovici výšky',
  rise_time: 'Čas nárastu', decay_time: 'Čas poklesu', asymmetry: 'Asymetria (pokles / nárast)',
  periastron_distance_rstar: 'Vzdialenosť v periastre',
  f1: 'f1, 90. harmonická', f2: 'f2, 91. harmonická', f1_harmonic: 'f1 / f_orb', f2_harmonic: 'f2 / f_orb',
  beat_period: 'Perióda záznejov', beat_amplitude: 'Amplitúda záznejov', n_modes: 'Nájdené módy kmitov', n_harmonic: 'Presné harmonické',
};
// a half-sentence under a number that would otherwise look inconsistent with another part of the page
export const NOTES = {
  i: 'nie je meranie: fit s voľným sklonom; pri pohľade takmer kolmo na dráhu mení sklon v našom modeli tvar zjasnenia o menej ako 3 %; pozri kontrolu sklonu',
  omega: 'nie je meranie: hodnota z fitu s voľným sklonom; pri katalógovom sklone 5,5° mení natočenie tvar zjasnenia o menej ako 3 %',
  periastron_distance_rstar: 'z nášho fitu excentricity; 3D príbeh vyššie počíta s katalógovou dráhou, preto je tam číslo o niečo iné',
};

export const DIGITS = { beat_amplitude: 2, period: 6, period_err: 6, period_kepler: 6, period_err_kepler: 6, t0: 3, e: 3, i: 1, omega: 1, f1: 5, f2: 5, f1_harmonic: 3, f2_harmonic: 3, beat_period: 2, asymmetry: 2, amplitude: 2, amplitude_kepler: 2, amplitude_tess: 2, amplitude_scatter: 2, fwhm: 1, rise_time: 1, decay_time: 1, tess_oc_median: 2 };

// Chart series colours, in fixed order (validated on the dark chart surface).
export const SERIES = ['var(--s1)', 'var(--s2)', 'var(--s3)'];

// The practical part: the Streamlit analysis app the closing section links to. Locally it runs at this address
// (`streamlit run app.py`); change it to the deployed address if the app is hosted.
export const APP_URL = 'http://localhost:8501';

// a sentence under a check row whose verdict needs context (regex on the module's check name); a third item is
// the `help` of a "?" on that row (same shape as a figure's help)
export const CHECK_NOTES = [
  [/^sklon i/i, 'Nezhoda je očakávaná. V našom modeli vstupuje sklon len cez člen 3·sin²i·sin²(ν − ω); pri i = 5,5° je sin²i ≈ 0,01 a člen mení zjasnenie najviac o 3 %, teda o ≈ 0,02 % toku. Slapové vlnenie s amplitúdou ≈ 0,1 % je väčšie a fit s voľným sklonom ho „dolaďuje“ sklonom: dostane i = 26° a e = 0,77 pri prakticky rovnakej kvalite (χ²/ν 910 oproti 926). Náš model s voľnou amplitúdou preto sklon neurčí: pri sklone pevne nastavenom na 0° až 30° je fit rovnako dobrý (χ²/ν 905 – 941), až od 40° sa zreteľne zhorší (χ²/ν 1520). Po odčítaní slapových pulzácií dáva krivka hornú hranicu i ≲ 20°, katalógových 5,5° je v tomto rozsahu. Katalógových 5,50° ± 0,10° (Welsh et al. 2011) pochádza z úplného fyzikálneho modelu sústavy (Rocheho tvar hviezd, vzájomné ožarovanie) fitovaného naraz na svetelnú krivku a radiálne rýchlosti: výšku zjasnenia v ňom určujú hmotnosti, polomery a dráha a sklon prezrádza aj malá asymetria a posun vrcholu.', HELP_I],
];
