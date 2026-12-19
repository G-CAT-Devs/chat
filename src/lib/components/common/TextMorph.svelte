<script lang="ts">
	// Hairline UI · text-morph · MIT License
	// Copyright (c) 2026 Hairline UI · https://hairlineui.com/license#components
	// Ported to Svelte 5 by GCAT. Behaviour kept; React idioms replaced with runes.
	// Adapted for chat-gcat: no clsx/tailwind-merge dependency, plain class concatenation.

	import { onMount } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';

	type Glyph = { key: number; char: string };
	type Leaving = Glyph & { x: number; y: number };

	const EASE = 'cubic-bezier(0.16,1,0.3,1)';

	type Props = {
		/** The text to show. Changing it animates the morph. */
		text: string;
		/** Morph time in ms. */
		duration?: number;
		/** Where new letters come from: below ("up") or above ("down"). */
		direction?: 'up' | 'down';
		/** Ease the box's width too; turn off for text that wraps. */
		animateWidth?: boolean;
		class?: string;
	} & HTMLAttributes<HTMLSpanElement>;

	/**
	 * Keep the letters two texts share (longest common subsequence); everything else is new.
	 * Texts with little in common crossfade as a whole instead of flinging single letters.
	 */
	function morph(previous: Glyph[], text: string, nextKey: () => number): Glyph[] {
		const a = previous.map((g) => g.char);
		const b = Array.from(text);
		const fresh = () => b.map((char) => ({ key: nextKey(), char }));
		if (!a.length || !b.length) return fresh();

		const dp = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
		for (let i = a.length - 1; i >= 0; i--)
			for (let j = b.length - 1; j >= 0; j--)
				dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);

		if (dp[0][0] < Math.min(a.length, b.length) * 0.5) return fresh();

		const out: Glyph[] = [];
		let i = 0;
		let j = 0;
		while (j < b.length) {
			if (i < a.length && a[i] === b[j]) {
				out.push(previous[i++]);
				j++;
			} else if (i < a.length && dp[i + 1][j] >= dp[i][j + 1]) i++;
			else out.push({ key: nextKey(), char: b[j++] });
		}
		return out;
	}

	let {
		text,
		duration = 460,
		direction = 'up',
		animateWidth = true,
		class: klass = '',
		...rest
	}: Props = $props();

	let reduced = $state(false);
	// svelte-ignore state_referenced_locally
	let counter = text.length;
	const nextKey = () => ++counter;

	// Seeded from the first `text`; the effect below takes over on every change.
	// svelte-ignore state_referenced_locally
	let glyphs = $state<Glyph[]>(Array.from(text).map((char, i) => ({ key: i + 1, char })));
	let leaving = $state<Leaving[]>([]);

	let rootEl = $state<HTMLSpanElement | null>(null);
	const els = new Map<number, HTMLSpanElement>();
	let before: { at: Map<number, { x: number; y: number }>; width: number } | null = null;
	const rise = $derived(direction === 'up' ? 0.35 : -0.35);

	onMount(() => {
		const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
		const sync = () => (reduced = mq.matches);
		sync();
		mq.addEventListener('change', sync);
		return () => mq.removeEventListener('change', sync);
	});

	// 1. The text changed: note where every letter stands, then work out which letters stay.
	$effect(() => {
		const target = text;
		const current = glyphs.map((g) => g.char).join('');
		if (target === current) return;

		const root = rootEl;
		if (!root || reduced) {
			leaving = [];
			glyphs = Array.from(target).map((char) => ({ key: nextKey(), char }));
			return;
		}

		const box = root.getBoundingClientRect();
		const at = new Map<number, { x: number; y: number }>();
		els.forEach((el, key) => {
			const r = el.getBoundingClientRect();
			at.set(key, { x: r.left - box.left, y: r.top - box.top });
		});
		before = { at, width: box.width };

		const next = morph(glyphs, target, nextKey);
		const kept = new Set(next.map((g) => g.key));
		leaving = [
			...leaving,
			...glyphs
				.filter((g) => !kept.has(g.key))
				.map((g) => ({ ...g, ...(at.get(g.key) ?? { x: 0, y: 0 }) }))
		];
		glyphs = next;
	});

	// 2. The new letters are in place: glide the ones that stayed, raise the new ones, ease the width.
	$effect(() => {
		const snapshot = glyphs;
		const prev = before;
		const root = rootEl;
		if (!prev || !root) return;
		before = null;

		const box = root.getBoundingClientRect();
		let order = 0;
		for (const g of snapshot) {
			const el = els.get(g.key);
			if (!el) continue;
			const from = prev.at.get(g.key);
			if (from) {
				const r = el.getBoundingClientRect();
				const dx = from.x - (r.left - box.left);
				const dy = from.y - (r.top - box.top);
				if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5)
					el.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'none' }], {
						duration,
						easing: EASE
					});
			} else {
				el.animate(
					[
						{ opacity: 0, filter: 'blur(4px)', transform: `translateY(${rise}em)` },
						{ opacity: 1, filter: 'blur(0px)', transform: 'none' }
					],
					{ duration, easing: EASE, delay: Math.min(order++ * 16, 160), fill: 'backwards' }
				);
			}
		}

		if (animateWidth && Math.abs(prev.width - box.width) > 0.5) {
			// Hold the words on one line while the box is narrower than them, or the text would wrap mid-morph.
			root.style.whiteSpace = 'nowrap';
			const resize = root.animate([{ width: `${prev.width}px` }, { width: `${box.width}px` }], {
				duration,
				easing: EASE
			});
			resize.onfinish = resize.oncancel = () => {
				root.style.whiteSpace = '';
			};
		}
	});

	function done(key: number) {
		leaving = leaving.filter((g) => g.key !== key);
	}

	// Words stay unbroken; lines may only wrap at spaces.
	const words = $derived.by(() => {
		const out: Glyph[][] = [];
		for (const g of glyphs) {
			if (g.char === ' ' || !out.length || out[out.length - 1][0]?.char === ' ') out.push([g]);
			else out[out.length - 1].push(g);
		}
		return out;
	});

	function register(el: HTMLSpanElement, key: number): () => void {
		els.set(key, el);
		return () => {
			els.delete(key);
		};
	}

	/** A letter that is leaving lifts away and blurs out where it stood, then reports itself done. */
	function leavingAnimation(
		el: HTMLSpanElement,
		glyph: Leaving,
		lift: number,
		ms: number,
		onDone: (key: number) => void
	): () => void {
		const animation = el.animate(
			[
				{ opacity: 1, filter: 'blur(0px)', transform: 'none' },
				{ opacity: 0, filter: 'blur(4px)', transform: `translateY(${lift}em)` }
			],
			{ duration: ms * 0.6, easing: EASE, fill: 'forwards' }
		);
		animation.onfinish = () => onDone(glyph.key);
		return () => animation.cancel();
	}
</script>

<span bind:this={rootEl} class="relative inline-block {klass}" {...rest}>
	<span class="sr-only">{text}</span>
	{#each words as word, w (w)}
		<span aria-hidden="true" class="inline-block whitespace-pre">
			{#each word as g (g.key)}
				<span class="inline-block" {@attach (el) => register(el as HTMLSpanElement, g.key)}
					>{g.char}</span
				>
			{/each}
		</span>
	{/each}
	{#each leaving as g (`out-${g.key}`)}
		<span
			aria-hidden="true"
			class="pointer-events-none absolute whitespace-pre"
			style:left="{g.x}px"
			style:top="{g.y}px"
			{@attach (el) => leavingAnimation(el as HTMLSpanElement, g, -rise, duration, done)}
		>
			{g.char}
		</span>
	{/each}
</span>
