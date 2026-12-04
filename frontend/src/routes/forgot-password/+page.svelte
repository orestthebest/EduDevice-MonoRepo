<script>
	import { enhance } from '$app/forms';
	import AuthLayout from '$lib/components/AuthLayout.svelte';
	import { m } from '$lib/paraglide/messages.js';

	let { form } = $props();
</script>

<svelte:head>
	<title>{m.forgot_title()} · EduDevice</title>
</svelte:head>

<AuthLayout>
	<h1 class="text-center text-4xl font-bold">{m.forgot_title()}</h1>

	{#if form?.sent}
		<!-- Immer derselbe Text, egal ob es das Konto gibt -->
		<p class="mt-6 rounded-lg border border-success/30 bg-success/10 px-4 py-3 text-sm text-success-dark">
			{m.forgot_sent()}
		</p>
		<p class="mt-3 text-center text-sm text-subtle">{m.forgot_sent_hint()}</p>
	{:else}
		<p class="mt-2 text-center text-subtle">{m.forgot_subtitle()}</p>

		{#if form?.error}
			<p class="mt-6 rounded-lg border border-error/30 bg-error/10 px-4 py-3 text-sm text-error">{form.error}</p>
		{/if}

		<form method="POST" use:enhance class="mt-8 flex flex-col gap-6">
			<div>
				<label for="email" class="label">{m.email()}</label>
				<input type="email" id="email" name="email" required autocomplete="email" value={form?.email ?? ''} class="input" />
			</div>
			<button type="submit" class="btn-primary">{m.forgot_button()}</button>
		</form>
	{/if}

	<p class="mt-6 text-center text-sm">
		<a href="/login" class="font-medium text-accent hover:text-accent-darker">{m.back_to_login()}</a>
	</p>
</AuthLayout>
