<script lang="ts">
	import { onMount, getContext } from 'svelte';
	import type { Writable } from 'svelte/store';
	import { getPlan, type PlanResponse } from '$lib/apis/plan';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import { formatNumber } from '$lib/utils';
	import UserSettingSection from './UserSettingSection.svelte';

	const i18n: Writable<any> = getContext('i18n');

	type PeriodKey = 'five_hour' | 'daily' | 'weekly' | 'monthly';

	interface QuotaBar {
		key: PeriodKey;
		label: string;
		used: number;
		limit: number;
		percent: number;
		resetAt?: string;
		unit: 'usd' | 'tokens';
	}

	let loading = true;
	let planData: PlanResponse | null = null;

	const loadPlan = async () => {
		loading = true;
		const token = localStorage.getItem('token') || '';
		planData = await getPlan(token);
		loading = false;
	};

	onMount(() => {
		loadPlan();
	});

	const periodLabels: Record<PeriodKey, string> = {
		five_hour: '5-Hour Limit',
		daily: 'Daily Quota',
		weekly: 'Weekly Quota',
		monthly: 'Monthly Quota'
	};

	const getProgressColor = (percent: number) => {
		if (percent >= 90) return 'bg-red-500';
		if (percent >= 70) return 'bg-amber-500';
		return 'bg-emerald-500';
	};

	const calculatePercent = (used: number = 0, total: number = 0) => {
		if (!total || total <= 0) return 0;
		return Math.min(Math.round((used / total) * 100), 100);
	};

	const formatUsd = (value: number) => {
		return new Intl.NumberFormat('en-US', {
			style: 'currency',
			currency: 'USD',
			minimumFractionDigits: 2,
			maximumFractionDigits: 2
		}).format(value || 0);
	};

	const buildUsdBars = (data: PlanResponse): QuotaBar[] => {
		const periods: PeriodKey[] = ['five_hour', 'daily', 'weekly', 'monthly'];
		return periods
			.map((key) => {
				const usage = data.usage?.[key];
				const limit = Number(
					data.limits?.[`${key}_usd` as keyof typeof data.limits] ?? usage?.limit_usd ?? 0
				);
				const used = Number(usage?.used_usd ?? 0);
				return {
					key,
					label: periodLabels[key],
					used,
					limit,
					percent:
						typeof usage?.percent === 'number' ? usage.percent : calculatePercent(used, limit),
					resetAt: usage?.reset_at ?? data.reset_at?.[key],
					unit: 'usd' as const
				};
			})
			.filter((bar) => Number.isFinite(bar.limit) && bar.limit > 0);
	};

	const buildTokenBars = (data: PlanResponse): QuotaBar[] => {
		const periods: PeriodKey[] = ['five_hour', 'daily', 'weekly', 'monthly'];
		return periods
			.map((key) => {
				const limit = Number(data.limits?.[`${key}_tokens` as keyof typeof data.limits] ?? 0);
				const used = Number(data.usage?.[`${key}_tokens` as keyof typeof data.usage] ?? 0);
				return {
					key,
					label: periodLabels[key],
					used,
					limit,
					percent: calculatePercent(used, limit),
					resetAt: data.reset_at?.[key],
					unit: 'tokens' as const
				};
			})
			.filter((bar) => Number.isFinite(bar.limit) && bar.limit > 0);
	};

	$: usdBars = planData?.available ? buildUsdBars(planData) : [];
	$: tokenBars = planData?.available && usdBars.length === 0 ? buildTokenBars(planData) : [];
	$: upgradeUrl = planData?.links?.upgrade || '/subscription';
</script>

<div class="flex flex-col h-full justify-between space-y-4 text-sm">
	<div class="space-y-6 overflow-y-auto max-h-[28rem] pr-1">
		{#if loading}
			<div class="flex justify-center items-center py-12">
				<Spinner className="size-6" />
			</div>
		{:else if !planData || !planData.available}
			<div class="rounded-xl border border-gray-100 dark:border-gray-800 p-6 text-center space-y-3">
				<div class="text-gray-500 dark:text-gray-400">
					{$i18n.t('Unable to load plan details at this time.')}
				</div>
				{#if planData?.reason}
					<div class="text-[0.6875rem] text-gray-400 dark:text-gray-500">
						{$i18n.t('Error')}: {planData.reason}
					</div>
				{/if}
				<button
					class="px-4 py-1.5 text-xs font-medium rounded-lg bg-gray-100 hover:bg-gray-200 dark:bg-gray-800 dark:hover:bg-gray-700 transition"
					on:click={loadPlan}
				>
					{$i18n.t('Retry')}
				</button>
			</div>
		{:else}
			{#if planData.stale}
				<div
					class="bg-amber-500/10 border border-amber-500/20 text-amber-600 dark:text-amber-400 text-xs px-3 py-2 rounded-lg"
				>
					{$i18n.t('Showing approximate or cached usage data.')}
				</div>
			{/if}

			<!-- Plan Status Card -->
			<UserSettingSection title={$i18n.t('Current Plan')}>
				<div
					class="flex items-center justify-between p-4 rounded-xl border border-gray-100 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-900/50"
				>
					<div class="space-y-1">
						<div class="flex items-center space-x-2">
							<span class="font-semibold text-base"
								>{planData.plan?.name || $i18n.t('Standard')}</span
							>
							{#if planData.plan?.status === 'active'}
								<span
									class="px-2 py-0.5 text-[0.6875rem] font-medium bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 rounded-full"
								>
									{$i18n.t('Active')}
								</span>
							{:else if planData.plan?.status}
								<span
									class="px-2 py-0.5 text-[0.6875rem] font-medium bg-red-500/10 text-red-600 dark:text-red-400 rounded-full"
								>
									{planData.plan.status}
								</span>
							{/if}
						</div>
						{#if planData.plan?.expires_at}
							<div class="text-xs text-gray-500 dark:text-gray-400">
								{$i18n.t('Expires at')}: {new Date(planData.plan.expires_at).toLocaleDateString()}
							</div>
						{/if}
					</div>
					<a
						href={upgradeUrl}
						target="_blank"
						rel="noopener noreferrer"
						class="px-3 py-1.5 text-xs font-medium rounded-lg bg-black text-white hover:bg-gray-800 dark:bg-white dark:text-black dark:hover:bg-gray-200 transition"
					>
						{$i18n.t('Upgrade / Renew')}
					</a>
				</div>
			</UserSettingSection>

			<!-- USD quotas enforce the subscription. Token bars are shown only when
			     no USD cap is configured, so the two units never compete. -->
			<UserSettingSection title={$i18n.t('Quota and Usage')}>
				<div class="space-y-4">
					{#each usdBars as bar (bar.key)}
						<div class="space-y-1.5">
							<div class="flex justify-between text-xs">
								<span class="font-medium">{$i18n.t(bar.label)}</span>
								<span class="text-gray-500">
									{formatUsd(bar.used)} / {formatUsd(bar.limit)} ({bar.percent}%)
								</span>
							</div>
							<div class="h-2 w-full bg-gray-100 dark:bg-gray-800 rounded-full overflow-hidden">
								<div
									class="h-full {getProgressColor(bar.percent)} transition-all duration-300"
									style="width: {bar.percent}%"
								/>
							</div>
							<div class="flex justify-between gap-3 text-[0.6875rem] text-gray-400">
								<span>{formatUsd(Math.max(bar.limit - bar.used, 0))} {$i18n.t('left')}</span>
								{#if bar.resetAt}
									<span>{$i18n.t('Resets at')}: {new Date(bar.resetAt).toLocaleString()}</span>
								{/if}
							</div>
						</div>
					{/each}

					{#each tokenBars as bar (bar.key)}
						<div class="space-y-1.5">
							<div class="flex justify-between text-xs">
								<span class="font-medium">{$i18n.t(bar.label)}</span>
								<span class="text-gray-500">
									{formatNumber(bar.used)} / {formatNumber(bar.limit)} ({bar.percent}%)
								</span>
							</div>
							<div class="h-2 w-full bg-gray-100 dark:bg-gray-800 rounded-full overflow-hidden">
								<div
									class="h-full {getProgressColor(bar.percent)} transition-all duration-300"
									style="width: {bar.percent}%"
								/>
							</div>
							{#if bar.resetAt}
								<div class="text-[0.6875rem] text-gray-400">
									{$i18n.t('Resets at')}: {new Date(bar.resetAt).toLocaleString()}
								</div>
							{/if}
						</div>
					{/each}

					{#if usdBars.length === 0 && tokenBars.length === 0}
						<div class="text-xs text-gray-500 dark:text-gray-400">
							{$i18n.t('Standard catalog access.')}
						</div>
					{/if}
				</div>
			</UserSettingSection>

			<!-- Models in Plan -->
			<UserSettingSection title={$i18n.t('Included Models')}>
				<div
					class="p-3 rounded-xl border border-gray-100 dark:border-gray-800 text-xs text-gray-600 dark:text-gray-300"
				>
					{#if planData.plan?.models === '*'}
						{$i18n.t('All available models are included in your plan.')}
					{:else if Array.isArray(planData.plan?.models)}
						<div class="flex flex-wrap gap-1.5">
							{#each planData.plan.models as m}
								<span
									class="px-2 py-0.5 rounded-md bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300"
								>
									{m}
								</span>
							{/each}
						</div>
					{:else}
						{$i18n.t('Standard catalog access.')}
					{/if}
				</div>
			</UserSettingSection>

			<!-- Wallet / Balance (PAYG mode) -->
			{#if planData.mode === 'payg' || (planData.wallet_cents && planData.wallet_cents > 0)}
				<UserSettingSection title={$i18n.t('Wallet Balance')}>
					<div
						class="flex justify-between items-center p-3 rounded-xl border border-gray-100 dark:border-gray-800"
					>
						<span class="text-xs text-gray-500">{$i18n.t('Available credit')}</span>
						<span class="font-semibold text-sm"
							>${((planData.wallet_cents || 0) / 100).toFixed(2)}</span
						>
					</div>
				</UserSettingSection>
			{/if}
		{/if}
	</div>
</div>
