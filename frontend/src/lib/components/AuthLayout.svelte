<script>
	// children = das Formular (Login oder Register)
	let { children } = $props();

	import { m } from '$lib/paraglide/messages.js';
	import LanguageSwitcher from '$lib/components/LanguageSwitcher.svelte';
	import { onMount } from 'svelte';

	// Bewegter Verlauf: jeder Fleck wandert auf einer zufälligen, nie wiederholten Bahn.
	// Bahn = Summe aus 2 Sinuswellen mit zufälliger Geschwindigkeit und Startpunkt -> immer in Bewegung.
	const SPEED = 1; // 1 = normal, 2 = doppelt so schnell, 0.5 = halb so schnell
	let blobs = [];

	onMount(() => {
		if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;

		const rand = (a, b) => a + Math.random() * (b - a);
		const wave = () => ({ speed: rand(0.6, 1.2), speed2: rand(0.25, 0.6), phase: rand(0, 6.28), phase2: rand(0, 6.28) });
		const paths = blobs.map(() => ({ x: wave(), y: wave(), s: wave() }));

		// Wert zwischen -1 und 1 zum Zeitpunkt t
		const at = (w, t) => 0.6 * Math.sin(w.speed * t + w.phase) + 0.4 * Math.sin(w.speed2 * t + w.phase2);

		let frame;
		const tick = (now) => {
			const t = (now / 1000) * SPEED;
			blobs.forEach((el, i) => {
				const p = paths[i];
				el.style.transform = `translate(${at(p.x, t) * 30}%, ${at(p.y, t) * 30}%) scale(${1 + at(p.s, t) * 0.15})`;
			});
			frame = requestAnimationFrame(tick);
		};
		frame = requestAnimationFrame(tick);
		return () => cancelAnimationFrame(frame); // beim Verlassen der Seite stoppen
	});
</script>

<div class="grid min-h-screen lg:grid-cols-[42%_1fr]">

	<!-- Linke Seite: bewegter Marken-Verlauf mit Slogan (nur auf großen Bildschirmen) -->
	<aside class="auth-mesh relative hidden flex-col justify-center overflow-hidden px-16 py-12 text-white lg:flex">
		<!-- 3 weiche Farbflecken, die langsam wandern und ineinander übergehen -->
		<div bind:this={blobs[0]} class="blob b1" aria-hidden="true"></div>
		<div bind:this={blobs[1]} class="blob b2" aria-hidden="true"></div>
		<div bind:this={blobs[2]} class="blob b4" aria-hidden="true"></div>

		<h2 class="relative max-w-md text-5xl leading-[1.1] font-bold tracking-tight">
			{m.auth_slogan()}
		</h2>
		<p class="relative mt-6 max-w-sm text-white/85">
			{m.auth_subslogan()}
		</p>
	</aside>

	<!-- Rechte Seite: Logo oben rechts, Formular in der Mitte -->
	<main class="flex min-h-screen flex-col bg-white px-6 py-6 sm:px-10 sm:py-8">
		<div class="flex items-center justify-between">
			<LanguageSwitcher />
			<img src="/EduDeviceFlow.png" alt="EduDevice" class="h-12 w-auto sm:h-16" />
		</div>
			<div class="flex flex-1 items-center justify-center py-10">
			<div class="w-full max-w-md">
				{@render children()}
			</div>
		</div>
	</main>
</div>

<style>
	/* Grundfarbe: Blau-Violett aus dem Manual; die Flecken liegen darüber */
	.auth-mesh {
		background-color: #4a5ff7;
		isolation: isolate;
	}

	/* Jeder Fleck = Kreis mit weichem Rand (Farbe -> durchsichtig), daher keine harten Kanten */
	.blob {
		position: absolute;
		z-index: -1;
		width: 120%;
		aspect-ratio: 1;
		border-radius: 50%;
		will-change: transform;
	}
	.b1 { /* Bright Blue, oben links */
		top: -40%; left: -40%;
		background: radial-gradient(circle, #00a3ff 0%, #00a3ff 20%, transparent 70%);
	}
	.b2 { /* Accent-Lila, rechts */
		top: 15%; right: -60%;
		background: radial-gradient(circle, #8b2fe8 0%, #8b2fe8 20%, transparent 70%);
	}
	.b4 { /* helleres Lila für Tiefe, Mitte links */
		top: 25%; left: -60%;
		background: radial-gradient(circle, #a35cf0 0%, transparent 65%);
	}
</style>
