<?php
defined('ABSPATH') || exit;

final class DHM_Admin {
	private const CAPABILITY = 'manage_options';

	public static function init(): void {
		add_action('admin_menu', [self::class, 'menu']);
		add_action('admin_enqueue_scripts', [self::class, 'assets']);
		add_filter('admin_body_class', [self::class, 'body_class']);
		add_action('admin_post_dhm_save_plan', [self::class, 'save_plan']);
		add_action('admin_post_dhm_toggle_plan', [self::class, 'toggle_plan']);
		add_action('admin_post_dhm_grant_subscription', [self::class, 'grant_subscription']);
		add_action('admin_post_dhm_cancel_subscription', [self::class, 'cancel_subscription']);
	}

	public static function body_class(string $classes): string {
		$page = isset($_GET['page']) ? sanitize_key(wp_unslash($_GET['page'])) : '';
		return str_starts_with($page, 'dhm-') ? $classes . ' dhm-admin-body' : $classes;
	}

	public static function menu(): void {
		add_menu_page('إدارة العضويات', 'العضويات', self::CAPABILITY, 'dhm-dashboard', [self::class, 'render'], 'dashicons-money-alt', 58);
		add_submenu_page('dhm-dashboard', 'نظرة عامة على العضويات', 'نظرة عامة', self::CAPABILITY, 'dhm-dashboard', [self::class, 'render']);
		add_submenu_page('dhm-dashboard', 'خطط العضوية', 'الخطط', self::CAPABILITY, 'dhm-plans', [self::class, 'render']);
		add_submenu_page('dhm-dashboard', 'اشتراكات المستخدمين', 'الاشتراكات', self::CAPABILITY, 'dhm-subscriptions', [self::class, 'render']);
		add_submenu_page('dhm-dashboard', 'سجل الدفعات', 'الدفعات', self::CAPABILITY, 'dhm-payments', [self::class, 'render']);
		add_submenu_page('dhm-dashboard', 'إعدادات العضويات', 'الإعدادات', self::CAPABILITY, 'dhm-settings', [self::class, 'render']);
	}

	public static function assets(string $hook): void {
		if (strpos($hook, 'dhm-') === false) {
			return;
		}
		$path = DHM_PATH . 'assets/admin.css';
		wp_enqueue_style('dhm-admin', DHM_URL . 'assets/admin.css', [], is_file($path) ? (string) filemtime($path) : DHM_VERSION);
	}

	public static function render(): void {
		if (!current_user_can(self::CAPABILITY)) {
			wp_die(esc_html__('ليس لديك صلاحية للوصول إلى هذه الصفحة.', 'donghua-monetization'));
		}
		$page = isset($_GET['page']) ? sanitize_key(wp_unslash($_GET['page'])) : 'dhm-dashboard';
		$tabs = [
			'dhm-dashboard' => 'نظرة عامة',
			'dhm-plans' => 'الخطط',
			'dhm-subscriptions' => 'الاشتراكات',
			'dhm-payments' => 'الدفعات',
			'dhm-settings' => 'الإعدادات',
		];
		?>
		<div class="wrap dhm-wrap" dir="rtl">
			<header class="dhm-header">
				<div><span class="dhm-kicker">منصة الدونغهوا · العضويات</span><h1>إدارة العضويات</h1><p>خطط الاشتراك، صلاحيات الوصول، وسجل الدفعات.</p></div>
				<span class="dhm-version">الإصدار <?php echo esc_html(DHM_VERSION); ?></span>
			</header>
			<nav class="dhm-tabs" aria-label="التنقل">
				<?php foreach ($tabs as $slug => $label) : ?>
					<a class="<?php echo $page === $slug ? 'is-active' : ''; ?>" href="<?php echo esc_url(admin_url('admin.php?page=' . $slug)); ?>"><?php echo esc_html($label); ?></a>
				<?php endforeach; ?>
			</nav>
			<?php self::notice(); ?>
			<main class="dhm-main">
				<?php
				switch ($page) {
					case 'dhm-plans': self::render_plans(); break;
					case 'dhm-subscriptions': self::render_subscriptions(); break;
					case 'dhm-payments': self::render_payments(); break;
					case 'dhm-settings': self::render_settings(); break;
					default: self::render_dashboard();
				}
				?>
			</main>
		</div>
		<?php
	}

	private static function notice(): void {
		if (empty($_GET['dhm_notice'])) {
			return;
		}
		$key = sanitize_key(wp_unslash($_GET['dhm_notice']));
		$messages = [
			'plan_saved' => 'تم حفظ الخطة.',
			'plan_updated' => 'تم تحديث حالة الخطة.',
			'subscription_granted' => 'تم منح العضوية اليدوية.',
			'subscription_cancelled' => 'تم إلغاء العضوية اليدوية وإيقاف صلاحياتها.',
			'invalid' => 'تعذر حفظ البيانات. راجع الحقول وحاول مرة أخرى.',
			'user_missing' => 'لم يتم العثور على المستخدم.',
		];
		if (isset($messages[$key])) {
			echo '<div class="notice notice-info is-dismissible"><p>' . esc_html($messages[$key]) . '</p></div>';
		}
	}

	private static function render_dashboard(): void {
		global $wpdb;
		$plans = $wpdb->prefix . 'dh_plans';
		$subs = $wpdb->prefix . 'dh_subscriptions';
		$payments = $wpdb->prefix . 'dh_payments';
		$active = (int) $wpdb->get_var("SELECT COUNT(*) FROM {$subs} WHERE status = 'active' AND (current_period_end IS NULL OR current_period_end > UTC_TIMESTAMP())");
		$plan_count = (int) $wpdb->get_var("SELECT COUNT(*) FROM {$plans} WHERE status = 'active'");
		$payment_count = (int) $wpdb->get_var("SELECT COUNT(*) FROM {$payments} WHERE status = 'completed'");
		$revenue_usd = (int) $wpdb->get_var("SELECT COALESCE(SUM(amount_minor), 0) FROM {$payments} WHERE status = 'completed' AND currency = 'USD'");
		?>
		<section class="dhm-metrics">
			<?php self::metric('الاشتراكات النشطة', number_format_i18n($active), 'منح يدوي أو مزود دفع متصل'); ?>
			<?php self::metric('الخطط المنشورة', number_format_i18n($plan_count), 'خطط ظاهرة للإدارة'); ?>
			<?php self::metric('الدفعات المسجلة', number_format_i18n($payment_count), 'الدفعات المؤكدة فقط'); ?>
			<?php self::metric('الإيرادات بالدولار', self::money($revenue_usd, 'USD'), 'الدفعات المؤكدة بالدولار فقط'); ?>
		</section>
		<section class="dhm-grid">
			<article class="dhm-card dhm-card-wide"><span class="dhm-kicker">الحالة</span><h2>أساس الإدارة جاهز</h2><p>يمكنك إنشاء الخطط، ربط مزايا الوصول، ومنح عضوية يدوية لمستخدم. سجل الدفعات يعرض الدفعات التي تسجلها بوابة الدفع بعد ربطها.</p></article>
			<article class="dhm-card"><span class="dhm-kicker">الخطوة التالية</span><h2>ربط الدفع</h2><p>تحصيل PayPal غير مفعل في هذه النسخة؛ لن يتم إنشاء عملية دفع أو تفعيل تلقائي قبل بناء التحقق من إشعارات Webhooks.</p></article>
		</section>
		<?php
	}

	private static function metric(string $label, string $value, string $hint): void {
		echo '<article class="dhm-metric"><span>' . esc_html($label) . '</span><strong>' . esc_html($value) . '</strong><small>' . esc_html($hint) . '</small></article>';
	}

	private static function render_plans(): void {
		global $wpdb;
		$table = $wpdb->prefix . 'dh_plans';
		$edit_id = isset($_GET['edit']) ? absint($_GET['edit']) : 0;
		$editing = $edit_id ? $wpdb->get_row($wpdb->prepare("SELECT * FROM {$table} WHERE id = %d", $edit_id)) : null;
		$plans = $wpdb->get_results("SELECT * FROM {$table} ORDER BY created_at DESC, id DESC LIMIT 100");
		$entitlements = [];
		if ($editing && $editing->entitlements) {
			$decoded = json_decode((string) $editing->entitlements, true);
			$entitlements = is_array($decoded) ? $decoded : [];
		}
		?>
		<div class="dhm-grid dhm-grid-plans">
			<section class="dhm-card">
				<span class="dhm-kicker">إعداد الخطة</span><h2><?php echo $editing ? 'تعديل الخطة' : 'خطة جديدة'; ?></h2>
				<form class="dhm-form" method="post" action="<?php echo esc_url(admin_url('admin-post.php')); ?>">
					<input type="hidden" name="action" value="dhm_save_plan">
					<input type="hidden" name="plan_id" value="<?php echo esc_attr((string) ($editing->id ?? 0)); ?>">
					<?php wp_nonce_field('dhm_save_plan'); ?>
					<label>اسم الخطة<input name="name" required maxlength="190" value="<?php echo esc_attr((string) ($editing->name ?? '')); ?>"></label>
					<label>الوصف<textarea name="description" rows="3"><?php echo esc_textarea((string) ($editing->description ?? '')); ?></textarea></label>
					<div class="dhm-form-row">
						<label>السعر<input name="price" inputmode="decimal" placeholder="0.00" required value="<?php echo esc_attr(isset($editing->price_minor) ? number_format(((int) $editing->price_minor) / 100, 2, '.', '') : ''); ?>"></label>
						<label>العملة<input name="currency" maxlength="3" value="<?php echo esc_attr((string) ($editing->currency ?? 'USD')); ?>"></label>
					</div>
					<div class="dhm-form-row">
						<label>فترة الفوترة<select name="billing_interval">
							<?php foreach (['day' => 'يوم', 'week' => 'أسبوع', 'month' => 'شهر', 'year' => 'سنة'] as $value => $label) : ?>
								<option value="<?php echo esc_attr($value); ?>" <?php selected((string) ($editing->billing_interval ?? 'month'), $value); ?>><?php echo esc_html($label); ?></option>
							<?php endforeach; ?>
						</select></label>
						<label>عدد الفترات<input type="number" name="billing_interval_count" min="1" max="24" value="<?php echo esc_attr((string) ($editing->billing_interval_count ?? 1)); ?>"></label>
					</div>
					<label>مزايا الوصول <small>ميزة واحدة في كل سطر بصيغة key=value، مثل premium_access=1</small><textarea name="entitlements" rows="4"><?php echo esc_textarea(self::format_entitlements($entitlements)); ?></textarea></label>
					<label class="dhm-check"><input type="checkbox" name="status" value="active" <?php checked((string) ($editing->status ?? 'active'), 'active'); ?>> نشر الخطة</label>
					<button class="button button-primary" type="submit">حفظ الخطة</button>
					<?php if ($editing) : ?><a class="button" href="<?php echo esc_url(admin_url('admin.php?page=dhm-plans')); ?>">إلغاء التعديل</a><?php endif; ?>
				</form>
			</section>
			<section class="dhm-card dhm-card-list"><span class="dhm-kicker">الخطط المحفوظة</span><h2>الخطط</h2>
				<?php if (!$plans) : ?><p class="dhm-empty">لا توجد خطط بعد. أنشئ أول خطة من النموذج.</p><?php else : ?>
					<div class="dhm-table-wrap"><table class="widefat striped dhm-table"><thead><tr><th>الخطة</th><th>السعر</th><th>الفترة</th><th>الحالة</th><th>إجراء</th></tr></thead><tbody>
					<?php foreach ($plans as $plan) : ?>
						<tr><td><strong><?php echo esc_html($plan->name); ?></strong><small><?php echo esc_html($plan->slug); ?></small></td><td><?php echo esc_html(self::money((int) $plan->price_minor, $plan->currency)); ?></td><td><?php echo esc_html(self::interval_label($plan->billing_interval, (int) $plan->billing_interval_count)); ?></td><td><span class="dhm-status dhm-status-<?php echo esc_attr($plan->status); ?>"><?php echo $plan->status === 'active' ? 'منشورة' : 'موقوفة'; ?></span></td><td class="dhm-actions">
							<a class="button button-small" href="<?php echo esc_url(add_query_arg(['page' => 'dhm-plans', 'edit' => (int) $plan->id], admin_url('admin.php'))); ?>">تعديل</a>
							<form method="post" action="<?php echo esc_url(admin_url('admin-post.php')); ?>"><input type="hidden" name="action" value="dhm_toggle_plan"><input type="hidden" name="plan_id" value="<?php echo esc_attr((string) $plan->id); ?>"><?php wp_nonce_field('dhm_toggle_plan_' . (int) $plan->id); ?><button class="button button-small" type="submit"><?php echo $plan->status === 'active' ? 'إيقاف' : 'نشر'; ?></button></form>
						</td></tr>
					<?php endforeach; ?>
					</tbody></table></div>
				<?php endif; ?>
			</section>
		</div>
		<?php
	}

	public static function save_plan(): void {
		self::authorize_post('dhm_save_plan');
		$name = isset($_POST['name']) ? sanitize_text_field(wp_unslash($_POST['name'])) : '';
		$description = isset($_POST['description']) ? sanitize_textarea_field(wp_unslash($_POST['description'])) : '';
		$price = isset($_POST['price']) ? trim((string) wp_unslash($_POST['price'])) : '';
		$currency = isset($_POST['currency']) ? strtoupper(sanitize_text_field(wp_unslash($_POST['currency']))) : 'USD';
		$interval = isset($_POST['billing_interval']) ? sanitize_key(wp_unslash($_POST['billing_interval'])) : 'month';
		$count = isset($_POST['billing_interval_count']) ? min(24, max(1, absint($_POST['billing_interval_count']))) : 1;
		$allowed_intervals = ['day', 'week', 'month', 'year'];
		if ($name === '' || strlen($name) > 190 || !preg_match('/^\d{1,8}(?:\.\d{1,2})?$/', $price) || !preg_match('/^[A-Z]{3}$/', $currency) || !in_array($interval, $allowed_intervals, true)) {
			self::redirect('dhm-plans', 'invalid');
		}

		$minor = (int) round((float) $price * 100);
		$entitlements = self::parse_entitlements(isset($_POST['entitlements']) ? (string) wp_unslash($_POST['entitlements']) : '');
		$status = isset($_POST['status']) && wp_unslash($_POST['status']) === 'active' ? 'active' : 'inactive';
		$id = isset($_POST['plan_id']) ? absint($_POST['plan_id']) : 0;
		$slug = sanitize_title($name);
		if ($slug === '') {
			$slug = 'plan-' . strtolower(wp_generate_password(8, false, false));
		}
		global $wpdb;
		$table = $wpdb->prefix . 'dh_plans';
		$duplicate = (int) $wpdb->get_var($wpdb->prepare("SELECT id FROM {$table} WHERE slug = %s AND id <> %d LIMIT 1", $slug, $id));
		if ($duplicate) {
			$slug .= '-' . strtolower(wp_generate_password(5, false, false));
		}
		$now = gmdate('Y-m-d H:i:s');
		$data = [
			'slug' => $slug,
			'name' => $name,
			'description' => $description,
			'status' => $status,
			'billing_interval' => $interval,
			'billing_interval_count' => $count,
			'price_minor' => $minor,
			'currency' => $currency,
			'entitlements' => wp_json_encode($entitlements),
			'updated_at' => $now,
		];
		if ($id) {
			$saved = $wpdb->update($table, $data, ['id' => $id]);
		} else {
			$data['created_at'] = $now;
			$saved = $wpdb->insert($table, $data);
			$id = (int) $wpdb->insert_id;
		}
		if ($saved !== false) {
			DHM_Platform_Sync::changed_plan((int) $id);
		}
		self::redirect('dhm-plans', $saved === false ? 'invalid' : ($id ? 'plan_saved' : 'plan_saved'));
	}

	public static function toggle_plan(): void {
		$id = isset($_POST['plan_id']) ? absint($_POST['plan_id']) : 0;
		self::authorize_post('dhm_toggle_plan_' . $id);
		if (!$id) {
			self::redirect('dhm-plans', 'invalid');
		}
		global $wpdb;
		$table = $wpdb->prefix . 'dh_plans';
		$status = $wpdb->get_var($wpdb->prepare("SELECT status FROM {$table} WHERE id = %d", $id));
		if ($status === null) {
			self::redirect('dhm-plans', 'invalid');
		}
		$updated = $wpdb->update($table, ['status' => $status === 'active' ? 'inactive' : 'active', 'updated_at' => gmdate('Y-m-d H:i:s')], ['id' => $id]);
		if ($updated !== false) {
			DHM_Platform_Sync::changed_plan($id);
		}
		self::redirect('dhm-plans', $updated === false ? 'invalid' : 'plan_updated');
	}

	private static function render_subscriptions(): void {
		global $wpdb;
		$plans_table = $wpdb->prefix . 'dh_plans';
		$subs_table = $wpdb->prefix . 'dh_subscriptions';
		$plans = $wpdb->get_results("SELECT id, name, billing_interval, billing_interval_count FROM {$plans_table} WHERE status = 'active' ORDER BY name ASC");
		$rows = $wpdb->get_results("SELECT s.*, p.name AS plan_name, u.user_login, u.user_email FROM {$subs_table} s LEFT JOIN {$plans_table} p ON p.id = s.plan_id LEFT JOIN {$wpdb->users} u ON u.ID = s.user_id ORDER BY s.id DESC LIMIT 100");
		?>
		<div class="dhm-grid dhm-grid-plans">
			<section class="dhm-card"><span class="dhm-kicker">إدارة الوصول</span><h2>منح عضوية يدوية</h2><p>هذا التفعيل مجاني ويدوي، ولا يسجل دفعة مالية.</p>
				<form class="dhm-form" method="post" action="<?php echo esc_url(admin_url('admin-post.php')); ?>">
					<input type="hidden" name="action" value="dhm_grant_subscription"><?php wp_nonce_field('dhm_grant_subscription'); ?>
					<label>بريد المستخدم أو رقم حسابه<input name="user_lookup" required autocomplete="off"></label>
					<label>الخطة<select name="plan_id" required><option value="">اختر خطة</option><?php foreach ($plans as $plan) : ?><option value="<?php echo esc_attr((string) $plan->id); ?>"><?php echo esc_html($plan->name . ' · ' . self::interval_label($plan->billing_interval, (int) $plan->billing_interval_count)); ?></option><?php endforeach; ?></select></label>
					<button class="button button-primary" type="submit" <?php disabled(!$plans); ?>>منح الوصول</button>
				</form>
			</section>
			<section class="dhm-card dhm-card-list"><span class="dhm-kicker">آخر السجلات</span><h2>الاشتراكات</h2>
				<?php if (!$rows) : ?><p class="dhm-empty">لا توجد اشتراكات مسجلة.</p><?php else : ?>
				<div class="dhm-table-wrap"><table class="widefat striped dhm-table"><thead><tr><th>المستخدم</th><th>الخطة</th><th>الحالة</th><th>المصدر</th><th>بداية الفترة</th><th>نهاية الفترة</th><th>إجراء</th></tr></thead><tbody>
				<?php foreach ($rows as $row) : ?><tr><td><?php echo esc_html($row->user_email ?: $row->user_login ?: ('#' . $row->user_id)); ?><small>#<?php echo esc_html((string) $row->user_id); ?></small></td><td><?php echo esc_html($row->plan_name ?: 'خطة محذوفة'); ?></td><td><?php echo esc_html(self::status_label($row->status)); ?></td><td><?php echo $row->gateway === 'manual' ? 'يدوي / مجاني' : esc_html($row->gateway); ?></td><td><?php echo esc_html($row->current_period_start ?: '—'); ?></td><td><?php echo esc_html($row->current_period_end ?: '—'); ?></td><td>
					<?php if ($row->gateway === 'manual' && $row->status === 'active') : ?><form method="post" action="<?php echo esc_url(admin_url('admin-post.php')); ?>"><input type="hidden" name="action" value="dhm_cancel_subscription"><input type="hidden" name="subscription_id" value="<?php echo esc_attr((string) $row->id); ?>"><?php wp_nonce_field('dhm_cancel_subscription_' . (int) $row->id); ?><button class="button button-small" type="submit">إلغاء الوصول</button></form><?php else : ?>—<?php endif; ?>
				</td></tr><?php endforeach; ?>
				</tbody></table></div><?php endif; ?>
			</section>
		</div>
		<?php
	}

	public static function grant_subscription(): void {
		self::authorize_post('dhm_grant_subscription');
		$lookup = isset($_POST['user_lookup']) ? trim(sanitize_text_field(wp_unslash($_POST['user_lookup']))) : '';
		$plan_id = isset($_POST['plan_id']) ? absint($_POST['plan_id']) : 0;
		$user = ctype_digit($lookup) ? get_user_by('id', (int) $lookup) : get_user_by('email', $lookup);
		if (!$user) {
			self::redirect('dhm-subscriptions', 'user_missing');
		}
		global $wpdb;
		$plan = $wpdb->get_row($wpdb->prepare("SELECT * FROM {$wpdb->prefix}dh_plans WHERE id = %d AND status = 'active'", $plan_id));
		if (!$plan) {
			self::redirect('dhm-subscriptions', 'invalid');
		}

		$start = new DateTimeImmutable('now', new DateTimeZone('UTC'));
		$end = self::period_end($start, $plan->billing_interval, max(1, (int) $plan->billing_interval_count));
		if (!$end) {
			self::redirect('dhm-subscriptions', 'invalid');
		}
		$start_sql = $start->format('Y-m-d H:i:s');
		$end_sql = $end->format('Y-m-d H:i:s');
		$now = gmdate('Y-m-d H:i:s');
		$raw_entitlements = trim((string) $plan->entitlements);
		$entitlements = $raw_entitlements === '' ? [] : json_decode($raw_entitlements, true);
		if (!is_array($entitlements) || $wpdb->query('START TRANSACTION') === false) {
			self::redirect('dhm-subscriptions', 'invalid');
		}

		$inserted = $wpdb->insert($wpdb->prefix . 'dh_subscriptions', [
			'user_id' => (int) $user->ID,
			'plan_id' => (int) $plan->id,
			'gateway' => 'manual',
			'source' => 'manual',
			'status' => 'active',
			'started_at' => $start_sql,
			'current_period_start' => $start_sql,
			'current_period_end' => $end_sql,
			'auto_renew' => 0,
			'last_payment_status' => null,
			'created_at' => $now,
			'updated_at' => $now,
		]);
		if (!$inserted) {
			$wpdb->query('ROLLBACK');
			self::redirect('dhm-subscriptions', 'invalid');
		}
		$subscription_id = (int) $wpdb->insert_id;
		foreach ($entitlements as $key => $value) {
			$key = sanitize_key((string) $key);
			if ($key === '') {
				continue;
			}
			$entitlement_inserted = $wpdb->insert($wpdb->prefix . 'dh_entitlements', [
				'subscription_id' => $subscription_id,
				'user_id' => (int) $user->ID,
				'entitlement_key' => $key,
				'value' => maybe_serialize($value),
				'starts_at' => $start_sql,
				'ends_at' => $end_sql,
				'created_at' => $now,
			]);
			if ($entitlement_inserted === false) {
				$wpdb->query('ROLLBACK');
				self::redirect('dhm-subscriptions', 'invalid');
			}
		}
		if ($wpdb->query('COMMIT') === false) {
			$wpdb->query('ROLLBACK');
			self::redirect('dhm-subscriptions', 'invalid');
		}
		DHM_Platform_Sync::changed_user((int) $user->ID);
		self::redirect('dhm-subscriptions', 'subscription_granted');
	}

	public static function cancel_subscription(): void {
		$id = isset($_POST['subscription_id']) ? absint($_POST['subscription_id']) : 0;
		self::authorize_post('dhm_cancel_subscription_' . $id);
		if (!$id) {
			self::redirect('dhm-subscriptions', 'invalid');
		}

		global $wpdb;
		$table = $wpdb->prefix . 'dh_subscriptions';
		$subscription = $wpdb->get_row($wpdb->prepare(
			"SELECT id, status, gateway FROM {$table} WHERE id = %d LIMIT 1",
			$id
		));
		if (!$subscription || $subscription->gateway !== 'manual' || $subscription->status !== 'active') {
			self::redirect('dhm-subscriptions', 'invalid');
		}

		$now = gmdate('Y-m-d H:i:s');
		$updated = $wpdb->update($table, [
			'status' => 'cancelled',
			'cancelled_at' => $now,
			'auto_renew' => 0,
			'cancel_at_period_end' => 0,
			'updated_at' => $now,
		], ['id' => $id, 'status' => 'active', 'gateway' => 'manual']);
		if ($updated === 1) {
			$user_id = (int) $wpdb->get_var($wpdb->prepare("SELECT user_id FROM {$table} WHERE id = %d", $id));
			DHM_Platform_Sync::changed_user($user_id);
		}
		self::redirect('dhm-subscriptions', $updated === 1 ? 'subscription_cancelled' : 'invalid');
	}

	private static function render_payments(): void {
		global $wpdb;
		$table = $wpdb->prefix . 'dh_payments';
		$rows = $wpdb->get_results("SELECT p.*, u.user_email FROM {$table} p LEFT JOIN {$wpdb->users} u ON u.ID = p.user_id ORDER BY p.id DESC LIMIT 100");
		?>
		<section class="dhm-card"><span class="dhm-kicker">السجل المالي</span><h2>الدفعات</h2><p class="dhm-inline-note">لا تُعتبر العضوية اليدوية دفعة، ولا يتم تسجيل أي دفعة إلا بعد إضافة تكامل بوابة موثّق.</p>
			<?php if (!$rows) : ?><p class="dhm-empty">لا توجد دفعات مسجلة حتى الآن.</p><?php else : ?>
			<div class="dhm-table-wrap"><table class="widefat striped dhm-table"><thead><tr><th>المستخدم</th><th>البوابة</th><th>رقم العملية</th><th>الحالة</th><th>المبلغ</th><th>التاريخ</th></tr></thead><tbody>
			<?php foreach ($rows as $row) : ?><tr><td><?php echo esc_html($row->user_email ?: ('#' . $row->user_id)); ?></td><td><?php echo esc_html($row->gateway); ?></td><td><?php echo esc_html($row->gateway_transaction_id); ?></td><td><?php echo esc_html(self::status_label($row->status)); ?></td><td><?php echo esc_html(self::money((int) $row->amount_minor, $row->currency)); ?></td><td><?php echo esc_html($row->paid_at ?: $row->created_at); ?></td></tr><?php endforeach; ?>
			</tbody></table></div><?php endif; ?>
		</section>
		<?php
	}

	private static function render_settings(): void {
		?>
		<section class="dhm-card dhm-settings-card"><span class="dhm-kicker">الإعدادات</span><h2>بوابات الدفع</h2><div class="dhm-gateway-state"><span class="dhm-state-dot"></span><div><strong>PayPal غير موصول</strong><p>إعدادات الدفع والتحصيل غير مفعلة في هذه النسخة. لن تظهر أزرار شراء ولن تُفعّل العضويات تلقائيًا. الخطوة التالية هي ربط بيئة PayPal التجريبية والتحقق من التوقيع والإشعارات الواردة قبل السماح بالتحصيل.</p></div></div><h3>العملة الافتراضية</h3><p>تُحفظ العملة على كل خطة بشكل مستقل. أدخل رمز العملة المكوّن من ثلاثة أحرف، مثل USD أو SAR.</p></section>
		<?php
	}

	private static function authorize_post(string $nonce_action): void {
		if (!current_user_can(self::CAPABILITY)) {
			wp_die(esc_html__('ليست لديك صلاحية لتنفيذ هذا الإجراء.', 'donghua-monetization'), 403);
		}
		check_admin_referer($nonce_action);
	}

	private static function redirect(string $page, string $notice): void {
		wp_safe_redirect(add_query_arg(['page' => $page, 'dhm_notice' => $notice], admin_url('admin.php')));
		exit;
	}

	private static function parse_entitlements(string $input): array {
		$result = [];
		foreach (preg_split('/\r\n|\r|\n/', $input) as $line) {
			$line = trim($line);
			if ($line === '' || !str_contains($line, '=')) {
				continue;
			}
			[$key, $value] = array_map('trim', explode('=', $line, 2));
			$key = sanitize_key($key);
			if ($key !== '') {
				$result[$key] = sanitize_text_field($value);
			}
		}
		return $result;
	}

	private static function format_entitlements(array $values): string {
		$lines = [];
		foreach ($values as $key => $value) {
			$lines[] = (string) $key . '=' . (is_scalar($value) ? (string) $value : wp_json_encode($value));
		}
		return implode("\n", $lines);
	}

	private static function money(int $minor, string $currency): string {
		return number_format_i18n($minor / 100, 2) . ' ' . strtoupper($currency);
	}

	private static function interval_label(string $interval, int $count): string {
		$labels = ['day' => 'يوم', 'week' => 'أسبوع', 'month' => 'شهر', 'year' => 'سنة'];
		$label = $labels[$interval] ?? $interval;
		return ($count > 1 ? $count . ' × ' : '') . $label;
	}

	private static function status_label(string $status): string {
		$labels = [
			'active' => 'نشط', 'pending' => 'قيد الانتظار', 'cancelled' => 'ملغى', 'expired' => 'منتهي',
			'completed' => 'مكتمل', 'failed' => 'فشل', 'refunded' => 'مسترد', 'reversed' => 'معكوس',
		];
		return $labels[$status] ?? $status;
	}

	/** Add calendar months and years without overflowing dates such as January 31. */
	private static function period_end(DateTimeImmutable $start, string $interval, int $count): ?DateTimeImmutable {
		if ($interval === 'day' || $interval === 'week') {
			$days = $interval === 'week' ? 7 * $count : $count;
			return $start->modify('+' . $days . ' days');
		}
		$months = $interval === 'year' ? 12 * $count : $count;
		if (!in_array($interval, ['month', 'year'], true)) {
			return null;
		}
		$target = $start->modify('first day of this month')->modify('+' . $months . ' months');
		if (!$target) {
			return null;
		}
		$day = min((int) $start->format('j'), (int) $target->format('t'));
		return $target->setDate((int) $target->format('Y'), (int) $target->format('n'), $day)
			->setTime((int) $start->format('H'), (int) $start->format('i'), (int) $start->format('s'));
	}
}
