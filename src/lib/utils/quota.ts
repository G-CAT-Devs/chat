import { getPlan, type PlanResponse } from '$lib/apis/plan';

export interface QuotaStatus {
	isHighUsage: boolean; // >= 80%
	isExceeded: boolean; // >= 100%
	highestPercent: number;
	period?: 'five_hour' | 'daily' | 'weekly' | 'monthly';
	resetAt?: string;
	actionUrl?: string;
}

export const ERROR_CODE_TRANSLATIONS: Record<string, string> = {
	five_hour_budget_exceeded: 'سقف سهمیهٔ پنج‌ساعته شما تمام شده است.',
	daily_budget_exceeded: 'سقف سهمیهٔ روزانه شما تمام شده است.',
	weekly_budget_exceeded: 'سقف سهمیهٔ هفتگی شما تمام شده است.',
	monthly_budget_exceeded: 'سقف سهمیهٔ ماهانه شما تمام شده است.',
	quota_exceeded: 'سهمیه شما تمام شده است. تا زمان بازنشانی یا ارتقای پلن صبر کنید.',
	rate_limited: 'تعداد درخواست‌های شما بیش از حد مجاز است. لطفاً کمی صبر کنید.',
	token_limit_exceeded: 'تعداد توکن‌های این درخواست از حد مجاز پلن شما بیشتر است.',
	model_not_allowed: 'این مدل در پلن فعلی شما فعال نیست.',
	model_not_in_plan: 'این مدل در پلن فعلی شما فعال نیست.',
	entitlement_unavailable: 'اشتراک فعالی برای حساب شما پیدا نشد.',
	key_mapping_unavailable:
		'کلید دسترسی حساب شما هنوز آماده نشده است. چند لحظه بعد دوباره تلاش کنید.',
	no_active_plan: 'شما در حال حاضر پلن فعالی ندارید.',
	insufficient_quota: 'سهمیه کافی برای انجام این عملیات وجود ندارد.',
	invalid_user_identity: 'هویت کاربری شما معتبر نیست. دوباره وارد شوید.',
	expired_user_identity: 'نشست کاربری منقضی شده است. دوباره وارد شوید.',
	missing_user_identity: 'هویت کاربری برای این درخواست ارسال نشده است. دوباره وارد شوید.'
};

export const checkQuotaStatus = async (token: string): Promise<QuotaStatus> => {
	try {
		const planData: PlanResponse = await getPlan(token);
		if (!planData || !planData.available) {
			return { isHighUsage: false, isExceeded: false, highestPercent: 0 };
		}

		const periods: Array<'five_hour' | 'daily' | 'weekly' | 'monthly'> = [
			'five_hour',
			'daily',
			'weekly',
			'monthly'
		];
		let maxPct = 0;
		let maxPeriod: QuotaStatus['period'] = undefined;
		let resetAt: string | undefined = undefined;

		// USD caps are the enforced quota; only fall back to token counters when
		// no currency cap is configured for the plan.
		for (const p of periods) {
			const usage = planData.usage?.[p];
			const limit = Number(
				planData.limits?.[`${p}_usd` as keyof typeof planData.limits] ?? usage?.limit_usd ?? 0
			);
			const used = Number(usage?.used_usd ?? 0);
			if (Number.isFinite(limit) && limit > 0) {
				const pct =
					typeof usage?.percent === 'number'
						? usage.percent
						: Math.min(Math.round((used / limit) * 100), 100);
				if (pct > maxPct) {
					maxPct = pct;
					maxPeriod = p;
					resetAt = usage?.reset_at ?? planData.reset_at?.[p];
				}
			}
		}

		if (maxPct === 0) {
			for (const p of ['daily', 'weekly', 'monthly'] as const) {
				const limit = planData.limits?.[`${p}_tokens` as keyof typeof planData.limits];
				const used = planData.usage?.[`${p}_tokens` as keyof typeof planData.usage];

				if (limit && limit > 0 && typeof used === 'number') {
					const pct = Math.min(Math.round((used / limit) * 100), 100);
					if (pct > maxPct) {
						maxPct = pct;
						maxPeriod = p;
						resetAt = planData.reset_at?.[p];
					}
				}
			}
		}

		return {
			isHighUsage: maxPct >= 80 && maxPct < 100,
			isExceeded: maxPct >= 100,
			highestPercent: maxPct,
			period: maxPeriod,
			resetAt,
			actionUrl: planData.links?.upgrade || '/subscription'
		};
	} catch (err) {
		console.error('Failed to check quota status:', err);
		return { isHighUsage: false, isExceeded: false, highestPercent: 0 };
	}
};
