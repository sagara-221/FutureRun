import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';
import '../api/api_client.dart'; // ImportantPoint
import 'video_box.dart';
import 'weather_panel.dart';

class ImportantPointCard extends StatelessWidget {
  final int index;
  final ImportantPoint point;
  final VideoPlayerController? controller;

  const ImportantPointCard({
    super.key,
    required this.index,
    required this.point,
    required this.controller,
  });

  String _kmText(double km) {
    final whole = km.roundToDouble();
    if (km == whole) return '${km.toStringAsFixed(0)}km';
    return '${km.toStringAsFixed(1)}km';
  }

  @override
  Widget build(BuildContext context) {
    final title = point.location.isNotEmpty
        ? point.location
        : (point.kilometer == 0 ? 'スタート地点' : '${_kmText(point.kilometer)}地点');

    final hasEta = (point.estimatedPassageTime ?? '').isNotEmpty;

    // 左側の「kmバッジ + ETA」
    final leftCluster = _LeftCluster(
      kmText: _kmText(point.kilometer),
      etaText: hasEta ? point.estimatedPassageTime! : null,
    );

    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          // 白いカード本体
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(16),
              boxShadow: const [
                BoxShadow(
                  color: Color(0x14000000),
                  blurRadius: 16,
                  offset: Offset(0, 8),
                ),
              ],
            ),
            child: LayoutBuilder(
              builder: (context, c) {
                final isNarrow = c.maxWidth < 720;

                // ── ヘッダー行 ──
                final headerRow = Row(
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    leftCluster,
                    Expanded(
                      child: Center(
                        child: Text(
                          title,
                          textAlign: TextAlign.center,
                          softWrap: true,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: Theme.of(context)
                              .textTheme
                              .titleMedium
                              ?.copyWith(fontWeight: FontWeight.w800),
                        ),
                      ),
                    ),
                    Opacity(opacity: 0, child: leftCluster),
                  ],
                );

                // ── 本文：天気/アドバイス ──
                final leftContent = Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const SizedBox(height: 12),
                    if (!isNarrow)
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Flexible(flex: 22, child: WeatherPanel(point)),
                          const SizedBox(width: 12),
                          Flexible(
                            flex: 24,
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text(
                                  '走り方',
                                  style: TextStyle(
                                    fontWeight: FontWeight.w700,
                                    color: Colors.black87,
                                  ),
                                ),
                                const SizedBox(height: 6),
                                Text(
                                  point.advice ?? 'アドバイス情報はありません',
                                  softWrap: true,
                                  style:
                                      const TextStyle(color: Colors.black87),
                                ),
                              ],
                            ),
                          ),
                        ],
                      )
                    else ...[
                      WeatherPanel(point),
                      const SizedBox(height: 12),
                      const Text(
                        '走り方',
                        style: TextStyle(
                          fontWeight: FontWeight.w700,
                          color: Colors.black87,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        point.advice ?? 'アドバイス情報はありません',
                        softWrap: true,
                        style: const TextStyle(color: Colors.black87),
                      ),
                    ],
                  ],
                );

                // ── 動画 or プレースホルダー ──
                final rightContent = Center(
                  child: controller != null
                      ? VideoBox(controller: controller)
                      : Container(
                          height: 180,
                          alignment: Alignment.center,
                          decoration: BoxDecoration(
                            color: const Color(0xFFF2F2F2),
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(
                                color: Colors.grey.shade300, width: 1),
                          ),
                          child: const Text(
                            '動画を生成しています…',
                            style: TextStyle(color: Colors.black54),
                          ),
                        ),
                );

                if (isNarrow) {
                  // スマホ表示（縦積み）
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      headerRow,
                      const SizedBox(height: 12),
                      leftContent,
                      const SizedBox(height: 12),
                      rightContent,
                    ],
                  );
                } else {
                  // PC/タブレット表示（横並び）
                  return Column(
                    children: [
                      headerRow,
                      const SizedBox(height: 12),
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.center,
                        children: [
                          Expanded(flex: 44, child: leftContent),
                          const SizedBox(width: 12),
                          Expanded(flex: 26, child: rightContent),
                        ],
                      ),
                    ],
                  );
                }
              },
            ),
          ),

          // —— 左に飛び出す番号丸 ——
          Positioned(
            left: -28,
            top: 16,
            child: CircleAvatar(
              radius: 16,
              backgroundColor: Colors.indigo,
              child: Text(
                '$index',
                style: const TextStyle(
                    color: Colors.white, fontWeight: FontWeight.w700),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/* ===== 左クラスタ（km + ETA） ===== */
class _LeftCluster extends StatelessWidget {
  final String kmText;
  final String? etaText;
  const _LeftCluster({required this.kmText, this.etaText});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        _KmBadge(text: kmText),
        if (etaText != null) ...[
          const SizedBox(width: 10),
          _EtaPill(timeText: etaText!),
        ],
      ],
    );
  }
}

/* ===== kmバッジ ===== */
class _KmBadge extends StatelessWidget {
  final String text;
  const _KmBadge({required this.text});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: const Color(0xFFE9EEFF),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: const Color(0xFFB6C3FF)),
        boxShadow: const [
          BoxShadow(color: Color(0x11000000), blurRadius: 6, offset: Offset(0, 2)),
        ],
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.flag, size: 16, color: Color(0xFF3F51B5)),
          const SizedBox(width: 6),
          Text(
            text,
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.w900,
                  color: const Color(0xFF1E3A8A),
                ),
          ),
        ],
      ),
    );
  }
}

/* ===== ETA ピル ===== */
class _EtaPill extends StatelessWidget {
  final String timeText; // "HH:MM:SS" を想定
  const _EtaPill({required this.timeText});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: const Color(0xFFF1F5FF),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: const Color(0xFFBDD3FF)),
        boxShadow: const [
          BoxShadow(color: Color(0x11000000), blurRadius: 6, offset: Offset(0, 2)),
        ],
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.schedule, size: 16, color: Color(0xFF0F52BA)),
          const SizedBox(width: 6),
          Text(
            '予測通過: $timeText',
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  fontWeight: FontWeight.w700,
                  color: const Color(0xFF0F286C),
                ),
          ),
        ],
      ),
    );
  }
}
