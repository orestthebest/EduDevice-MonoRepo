<script>
	// Gerät: Kopf- und Fußzeile, gleich auf jedem Bildschirm.
	// Kopf: Name, Bildschirm, Datum. Fuß: welche Tasten was tun, Seite.
	import { getLocale } from '$lib/paraglide/runtime.js';
	import { m } from '$lib/paraglide/messages.js';

	let { title, page = 0, pages = 1, children } = $props();
	const today = new Date().toLocaleDateString(getLocale(), { weekday: 'short', day: 'numeric', month: 'short' });
</script>

<div class="flex h-full flex-col">
	<header class="flex h-[1.9em] shrink-0 items-center gap-[0.6em] bg-black px-[0.6em] text-white">
		<span class="font-bold">EduDevice</span>
		<span class="flex-1 truncate">· {title}</span>
		<span class="shrink-0 text-[0.85em]">{today}</span>
	</header>

	<div class="min-h-0 flex-1 overflow-hidden">{@render children()}</div>

	<footer class="flex h-[1.6em] shrink-0 items-center gap-[0.8em] border-t-[0.08em] border-black px-[0.6em] text-[0.75em]">
		<span class="flex-1 truncate">{m.dev_footer()}</span>
		{#if pages > 1}<span class="shrink-0 tabular-nums">{page + 1}/{pages}</span>{/if}
	</footer>
</div>