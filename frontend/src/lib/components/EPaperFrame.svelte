<script>
	// Rahmen der E-Paper-Simulation: zeigt den Inhalt in der echten Pixelgröße des
	// Displays, verkleinert auf die verfügbare Breite (oder ungefähr in echter Größe).
	// "E-Paper-Look": nur so viele Graustufen wie das Display kann, harte Kanten, Papierton.
	// Beim Wechsel (refreshKey ändert sich) blinkt es wie ein echtes Voll-Refresh.
	import { basePx, levelTables } from '$lib/device.js';

	let { display, textMm, epaper = true, realSize = false, realTime = false, refreshKey, children } = $props();

	let avail = $state(0);
	const base = $derived(basePx(display, textMm));
	// echte Größe: CSS rechnet mit 96 px pro Zoll (am Bildschirm nur ungefähr)
	const realScale = $derived((display.mm[0] / 25.4) * 96 / display.width);
	const fitScale = $derived(avail ? Math.min(1, (avail - 32) / display.width) : 0.5);
	const scale = $derived(realSize ? realScale : fitScale);
	const tables = $derived(levelTables(display.levels));
	const filterId = $derived(`epaper-${display.id.replace('.', '-')}`);

	// Voll-Refresh: schwarz - weiß - schwarz - Inhalt (Dauer: echt oder kurz)
	let phase = $state(null); // null | 'black' | 'white'
	let first = true;
	$effect(() => {
		refreshKey;
		if (first) {
			first = false;
			return;
		}
		const total = (realTime ? display.refresh.full : 0.6) * 1000;
		const steps = ['black', 'white', 'black', 'white', null];
		const timers = steps.map((p, i) => setTimeout(() => (phase = p), (total / steps.length) * i));
		return () => timers.forEach(clearTimeout);
	});
</script>

<div bind:clientWidth={avail} class="w-full overflow-x-auto">
	<!-- Gehäuse: dunkler Rahmen um die aktive Fläche -->
	<div
		class="mx-auto rounded-2xl bg-[#3a3a3c] p-4 shadow-lg"
		style="width:{display.width * scale + 32}px"
	>
		<div style="width:{display.width * scale}px;height:{display.height * scale}px" class="overflow-hidden">
			<div
				class="relative overflow-hidden {epaper ? 'bg-white text-black' : 'bg-white text-navy'}"
				style="width:{display.width}px;height:{display.height}px;font-size:{base}px;line-height:1.25;
					transform:scale({scale});transform-origin:top left;{epaper ? `filter:url(#${filterId})` : ''}"
			>
				{@render children()}
				{#if phase}
					<div class="absolute inset-0 {phase === 'black' ? 'bg-black' : 'bg-white'}"></div>
				{/if}
			</div>
		</div>
	</div>
</div>

<!-- Graustufen-Filter: erst grau, dann auf die Stufen des Displays runden -->
<svg width="0" height="0" class="absolute" aria-hidden="true">
	<filter id={filterId} color-interpolation-filters="sRGB">
		<feColorMatrix type="saturate" values="0" />
		<feComponentTransfer>
			<feFuncR type="discrete" tableValues={tables[0]} />
			<feFuncG type="discrete" tableValues={tables[1]} />
			<feFuncB type="discrete" tableValues={tables[2]} />
		</feComponentTransfer>
	</filter>
</svg>