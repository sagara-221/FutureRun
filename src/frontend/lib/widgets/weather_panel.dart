import 'package:flutter/material.dart';
import '../api/api_client.dart';

/// 天気パネル（重要地点カード内で使用）
/// - weatherCondition を最優先、無ければ surroundings、さらに数値から推定
/// - 温度はレンジで色分け
/// - 風速は強さでアイコン＆色を切替
/// - 気温/体感温度が 5℃以下 or 25℃以上 のとき、温度値の直前に危険マークを表示
class WeatherPanel extends StatelessWidget {
  final ImportantPoint p;
  const WeatherPanel(this.p, {super.key});

  // ===== 表示用フォーマッタ =====
  String _deg(num? v) => v == null ? '—' : '${v.round()}℃';
  String _pct(num? v) => v == null ? '—' : '${v.round()}%';
  // サーバは m/s、UI も m/s 表示に統一（換算しない）
  String _mps(num? mps) => mps == null ? '—' : '${mps.toStringAsFixed(1)} m/s';
  String _dir(String? d) => (d == null || d.isEmpty) ? '—' : d;

  // ===== 危険温度判定（5℃以下 or 25℃以上） =====
  bool _isDangerTemp(num? t) {
    if (t == null) return false;
    final v = t.toDouble();
    return v <= 5 || v >= 25;
  }

  // ===== 温度に応じた色分け =====
  // 5℃以下：紫、5〜10：青、10〜15：黄、15〜20：オレンジ、20〜25：薄赤、25〜30：赤、30超：濃い赤
  Color _tempColor(num? t) {
    final v = (t ?? double.nan).toDouble();
    if (v.isNaN) return Colors.black87;
    if (v <= 5)   return const Color(0xFF7C3AED); // purple-600
    if (v <= 10)  return const Color(0xFF2563EB); // blue-600
    if (v <= 15)  return const Color(0xFFEAB308); // amber-500
    if (v <= 20)  return const Color(0xFFF97316); // orange-500
    if (v <= 25)  return const Color(0xFFFCA5A5); // red-200
    if (v <= 30)  return const Color(0xFFEF4444); // red-500
    return const Color(0xFFB91C1C);               // red-700
  }

  // ===== 風速に応じた見た目（アイコンと色） =====
  // <2: 静穏(グレー) / 2-5: 弱風(青) / 5-10: 風(濃い青) / 10-15: 強風(オレンジ) / >=15: 非常に強い(赤)
  _WindVisual _windVisual(num? mps) {
    final v = (mps ?? 0).toDouble();
    if (v < 2)   return _WindVisual(Icons.air_outlined, Colors.grey.shade600);
    if (v < 5)   return const _WindVisual(Icons.air, Color(0xFF60A5FA));
    if (v < 10)  return const _WindVisual(Icons.wind_power, Color(0xFF2563EB));
    if (v < 15)  return const _WindVisual(Icons.wind_power, Color(0xFFF59E0B));
    return const _WindVisual(Icons.wind_power, Color(0xFFEF4444));
  }

  // ===== ヘッダー用：天気の代表アイコン =====
  _WeatherIcon _pickWeatherIcon() {
    final base = (p.weatherCondition ?? p.surroundings ?? '').toLowerCase();
    bool hasAny(Iterable<String> keys) => keys.any((k) => base.contains(k));

    if (hasAny(['晴', '快晴', 'sunny', 'clear'])) {
      return const _WeatherIcon(Icons.wb_sunny, Color(0xFFF59E0B));
    }
    if (hasAny(['曇', 'くもり', 'cloud', 'overcast'])) {
      return const _WeatherIcon(Icons.cloud, Color(0xFF60A5FA));
    }
    if (hasAny(['雨', 'rain', 'shower', 'drizzle'])) {
      return const _WeatherIcon(Icons.umbrella, Color(0xFF38BDF8));
    }
    if (hasAny(['雪', 'snow', 'sleet'])) {
      return const _WeatherIcon(Icons.ac_unit, Color(0xFF67E8F9));
    }
    if (hasAny(['雷', '雷雨', 'thunder', 'storm'])) {
      return const _WeatherIcon(Icons.thunderstorm, Color(0xFF2563EB));
    }

    final t = p.temperature ?? 999;
    final h = p.humidity ?? 0;
    final wind = p.windStrength ?? 0;

    if (wind >= 10) return const _WeatherIcon(Icons.air, Color(0xFF2563EB));
    if (h >= 80)  return const _WeatherIcon(Icons.cloud_queue, Color(0xFF60A5FA));
    if (t <= 0)   return const _WeatherIcon(Icons.ac_unit, Color(0xFF67E8F9));
    if (t >= 30)  return const _WeatherIcon(Icons.wb_sunny, Color(0xFFF59E0B));
    return const _WeatherIcon(Icons.wb_sunny, Color(0xFFF59E0B));
  }

  @override
  Widget build(BuildContext context) {
    const bg = Color(0xFFEFF6FF);
    const border = Color(0xFFCCE3FF);
    final _WeatherIcon wi = _pickWeatherIcon();
    final _WindVisual wv = _windVisual(p.windStrength);

    Widget? _dangerIconFor(num? t) => _isDangerTemp(t)
        ? Padding(
            padding: const EdgeInsets.only(right: 6),
            child: Icon(
              Icons.warning_amber_rounded,
              size: 18,
              color: _tempColor(t),
              semanticLabel: '危険',
            ),
          )
        : null;

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: border),
        boxShadow: const [
          BoxShadow(color: Color(0x11000000), blurRadius: 8, offset: Offset(0, 2)),
        ],
      ),
      child: Column(
        children: [
          Row(
            children: [
              Text(
                '天気情報',
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                      color: const Color(0xFF0F286C),
                    ),
              ),
              const Spacer(),
              Icon(wi.icon, color: wi.color),
            ],
          ),
          const SizedBox(height: 8),

          // 気温：色分け + 危険マーク（値の左側）
          _WeatherRow(
            icon: Icons.thermostat_outlined,
            iconColor: _tempColor(p.temperature),
            label: '気温',
            valuePrefix: _dangerIconFor(p.temperature),
            value: _deg(p.temperature),
            valueColor: _tempColor(p.temperature),
          ),
          const Divider(height: 16, color: border),

          _WeatherRow(
            icon: Icons.water_drop_outlined,
            label: '湿度',
            value: _pct(p.humidity),
          ),
          const Divider(height: 16, color: border),

          // 体感温度：同じく色分け + 危険マーク
          _WeatherRow(
            icon: Icons.device_thermostat,
            iconColor: _tempColor(p.apparentTemperature),
            label: '体感温度',
            valuePrefix: _dangerIconFor(p.apparentTemperature),
            value: _deg(p.apparentTemperature),
            valueColor: _tempColor(p.apparentTemperature),
          ),
          const Divider(height: 16, color: border),

          // 風速：m/s 表示、強さに応じてアイコン＆色
          _WeatherRow(
            icon: wv.icon,
            iconColor: wv.color,
            label: '風速',
            value: _mps(p.windStrength),
            valueColor: wv.color,
          ),
          const Divider(height: 16, color: border),

          _WeatherRow(
            icon: Icons.explore_outlined,
            label: '風向',
            value: _dir(p.windDirection),
          ),
        ],
      ),
    );
  }
}

/* ===== ヘッダー用の簡易アイコン ===== */
class _WeatherIcon {
  final IconData icon;
  final Color color;
  const _WeatherIcon(this.icon, this.color);
}

/* ===== 風速ビジュアル ===== */
class _WindVisual {
  final IconData icon;
  final Color color;
  const _WindVisual(this.icon, this.color);
}

/* ===== 行コンポーネント ===== */
class _WeatherRow extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;
  final Color? valueColor;
  final Color? iconColor;
  /// 温度の「値」の左に並べる任意ウィジェット（危険マークなど）
  final Widget? valuePrefix;

  const _WeatherRow({
    required this.icon,
    required this.label,
    required this.value,
    this.valueColor,
    this.iconColor,
    this.valuePrefix,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Icon(
          icon,
          size: 18,
          color: iconColor ?? const Color(0xFF2563EB),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Text(label, style: const TextStyle(color: Colors.black87)),
        ),
        const SizedBox(width: 8),
        if (valuePrefix != null) valuePrefix!,
        Text(
          value,
          style: TextStyle(
            fontWeight: FontWeight.w700,
            color: valueColor ?? Colors.black87,
          ),
        ),
      ],
    );
  }
}
