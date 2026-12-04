<script>
	import { onMount } from 'svelte';
	import { enhance } from '$app/forms';
	import { replaceState } from '$app/navigation';
	import AuthLayout from '$lib/components/AuthLayout.svelte';
	import { m } from '$lib/paraglide/messages.js';

	let { form } = $props();

	// Der Token steht im Link NACH dem # (…/reset-password#token=...). Der Teil nach # wird nie an
	// einen Server geschickt, deshalb lesen wir ihn hier im Browser und schicken ihn mit dem Formular mit.
	let token = $state(null);
	let checked = $state(false); // erst nach onMount wissen wir, ob ein Token da ist

	onMount(() => {
		token = new URLSearchParams(location.hash.slice(1)).get('token');
		checked = true;
		// Token aus der Adresszeile entfernen (Verlauf, Screenshots)
		if (location.hash) replaceState(location.pathname, {});
	});

	const invalid = $derived(checked && (!token || form?.invalid));
</script>

<svelte:head>
	<title>{m.reset_title()} · EduDevice</title>
</svelte:head>

<AuthLayout>
	<h1 class="text-center text-4xl font-bold">{m.reset_title()}</h1>

	{#if invalid}
		<p class="mt-6 rounded-lg border border-error/30 bg-error/10 px-4 py-3 text-sm text-error">{m.reset_invalid()}</p>
		<a href="/forgot-password" class="btn-primary mt-6 block text-center">{m.reset_request_new()}</a>
	{:else if checked}
		<p class="mt-2 text-center text-subtle">{m.reset_subtitle()}</p>

		{#if form?.error}
			<p class="mt-6 rounded-lg border border-error/30 bg-error/10 px-4 py-3 text-sm text-error">{form.error}</p>
		{/if}

		<!-- use:enhance: Seite lädt nicht neu, der Token bleibt also erhalten -->
		<form method="POST" use:enhance class="mt-8 flex flex-col gap-6">
			<input type="hidden" name="token" value={token} />
			<div>
				<label for="password" class="label">{m.prof_new_password()}</label>
				<input type="password" id="password" name="password" required minlength="8" maxlength="72"
					placeholder={m.password_placeholder()} autocomplete="new-password" class="input" />
			</div>
			<div>
				<label for="repeat" class="label">{m.prof_repeat_password()}</label>
				<input type="password" id="repeat" name="repeat" required minlength="8" maxlength="72"
					autocomplete="new-password" class="input" />
			</div>
			<button type="submit" class="btn-primary">{m.reset_button()}</button>
		</form>
	{/if}

	<p class="mt-6 text-center text-sm">
		<a href="/login" class="font-medium text-accent hover:text-accent-darker">{m.back_to_login()}</a>
	</p>
</AuthLayout>
