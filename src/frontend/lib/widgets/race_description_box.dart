import 'package:flutter/material.dart';

/// 選択した大会の説明文を表示するボックス
/// - description が null/空ならプレースホルダーのみ表示
/// - description がある場合は太字の見出し「大会概要」を表示
class RaceDescriptionBox extends StatelessWidget {
  final String? description;
  const RaceDescriptionBox({super.key, this.description});

  @override
  Widget build(BuildContext context) {
    final has = (description != null && description!.trim().isNotEmpty);
    final text = has ? description!.trim() : '選択した大会の概要がここに表示されます。';

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFF8FAFF),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFE0E7FF)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.info_outline, size: 18, color: Color(0xFF2563EB)),
          const SizedBox(width: 8),
          Expanded(
            child: has
                ? Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '大会概要',
                        style: Theme.of(context).textTheme.titleSmall?.copyWith(
                              fontWeight: FontWeight.w700,
                              color: const Color(0xFF0F286C),
                            ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        text,
                        style: Theme.of(context)
                            .textTheme
                            .bodyMedium
                            ?.copyWith(color: Colors.black87, height: 1.4),
                      ),
                    ],
                  )
                : Text(
                    text,
                    style: Theme.of(context)
                        .textTheme
                        .bodyMedium
                        ?.copyWith(color: Colors.black87, height: 1.4),
                  ),
          ),
        ],
      ),
    );
  }
}
