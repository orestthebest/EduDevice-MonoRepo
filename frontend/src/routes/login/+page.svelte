<script>
	import AuthLayout from '$lib/components/AuthLayout.svelte';
	import { m } from '$lib/paraglide/messages.js';
	import { page } from '$app/state';

	// form enthält eine Fehlermeldung vom Login-Action.
	let { form } = $props();
</script>

<svelte:head>
	<title>{m.login_title()} · EduDevice</title>
</svelte:head>

<AuthLayout>
	<h1 class="text-center text-4xl font-bold">{m.login_title()}</h1>
	<p class="mt-2 text-center text-subtle">{m.login_subtitle()}</p>

	<!-- Nach "Passwort zurücksetzen" kommt man mit ?reset=1 hierher -->
	{#if page.url.searchParams.has('reset') && !form?.error}
		<p class="mt-6 rounded-lg border border-success/30 bg-success/10 px-4 py-3 text-sm text-success-dark">
			{m.reset_done()}
		</p>
	{/if}

	<!-- Fehlermeldung anzeigen, falls der Login fehlgeschlagen ist -->
	{#if form?.error}
		<p class="mt-6 rounded-lg border border-error/30 bg-error/10 px-4 py-3 text-sm text-error">
			{form.error}
		</p>
	{/if}

	<!-- Login-Formular: schickt Username + Passwort an den login-Action -->
	<form action="?/login" method="POST" class="mt-8 flex flex-col gap-6">
		<div>
			<label for="username" class="label">{m.username()}</label>
			<input
				type="text"
				id="username"
				name="username"
				required
				placeholder={m.username_placeholder()}
				autocomplete="username"
				value={form?.username ?? ''}
				class="input"
			/>
		</div>

		<div>
			<label for="password" class="label">{m.password()}</label>
			<input
				type="password"
				id="password"
				name="password"
				required
				placeholder="••••••••"
				autocomplete="current-password"
				class="input"
			/>
			<!-- Link direkt unter dem Passwort-Feld, rechtsbündig -->
			<p class="mt-1.5 text-right text-sm">
				<a href="/forgot-password" class="font-medium text-accent hover:text-accent-darker">{m.forgot_link()}</a>
			</p>
		</div>

		<button type="submit" class="btn-primary">{m.login_button()}</button>

		<!-- Link zur Registrierung für User ohne Account -->
		<p class="text-center text-sm text-subtle">
			{m.login_no_account()}
			<a href="/register" class="font-medium text-accent hover:text-accent-darker">{m.login_register_link()}</a>
		</p>
	</form>
</AuthLayout>