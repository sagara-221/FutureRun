import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_dropzone/flutter_dropzone.dart';

class CsvDropArea extends StatefulWidget {
  final void Function(Uint8List bytes, String name) onPick;
  final VoidCallback onClear;
  final String? fileName;

  const CsvDropArea({
    super.key,
    required this.onPick,
    required this.onClear,
    this.fileName,
  });

  @override
  State<CsvDropArea> createState() => _CsvDropAreaState();
}

class _CsvDropAreaState extends State<CsvDropArea> {
  late DropzoneViewController _dz;
  bool _highlight = false;
  String? _localFileName;

  @override
  void initState() {
    super.initState();
    _localFileName = widget.fileName;
  }

  bool _accepts(String name) {
    final n = name.toLowerCase();
    return n.endsWith('.csv'); // ここはCSVのみ許可（要件）
  }

  @override
  Widget build(BuildContext context) {
    final borderColor =
        _highlight ? const Color(0xFF2563EB) : const Color(0xFFE0E7FF);
    final bg = _highlight ? const Color(0xFFEFF6FF) : Colors.white;

    // 右側の「ファイルを選択」ボタンぶんのスペース
    const double rightGapForButton = 160;

    return SizedBox(
      height: 120,
      child: Stack(
        children: [
          // ▼ ドロップ受付レイヤ（右端にボタン領域を残す）
          Positioned.fill(
            right: rightGapForButton,
            child: DropzoneView(
              operation: DragOperation.copy,
              cursor: CursorType.Default,
              onCreated: (c) => _dz = c,
              onHover: () => setState(() => _highlight = true),
              onLeave: () => setState(() => _highlight = false),
              onDropFile: (DropzoneFileInterface f) async {
                setState(() => _highlight = false);

                final name = await _dz.getFilename(f);
                if (!_accepts(name)) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('CSV のみアップロードできます')),
                  );
                  return;
                }

                final bytes = await _dz.getFileData(f);
                setState(() => _localFileName = name);
                widget.onPick(bytes, name);
              },
            ),
          ),

          // ▼ 表示レイヤ（常に前面）
          Container(
            decoration: BoxDecoration(
              color: bg,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: borderColor, width: 2),
            ),
            padding: const EdgeInsets.all(12),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                const Icon(Icons.upload_file, color: Color(0xFF2563EB)),
                const SizedBox(width: 10),

                // 中央テキスト：未選択時は2行固定表示、選択時はファイル名を最大2行で省略
                Expanded(
                  child: _localFileName == null
                      ? const _HintTwoLines()
                      : Text(
                          '選択中: $_localFileName',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(color: Colors.black87),
                        ),
                ),

                if (_localFileName != null)
                  IconButton(
                    tooltip: 'クリア',
                    onPressed: () {
                      setState(() => _localFileName = null);
                      widget.onClear();
                    },
                    icon: const Icon(Icons.clear),
                  ),

                // 右側ボタン（一定幅を確保）
                SizedBox(
                  width: rightGapForButton,
                  child: ElevatedButton.icon(
                    style: ElevatedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 14,
                      ),
                      alignment: Alignment.center,
                    ),
                    onPressed: () async {
                      final files = await _dz.pickFiles(
                        multiple: false,
                        mime: const ['text/csv'],
                      );
                      if (files.isEmpty) return;
                      final f = files.first;
                      final name = await _dz.getFilename(f);
                      final bytes = await _dz.getFileData(f);
                      setState(() => _localFileName = name);
                      widget.onPick(bytes, name);
                    },
                    icon: const Icon(Icons.folder_open, size: 18),
                    label: const Text(
                      'ファイルを選択',
                      overflow: TextOverflow.ellipsis,
                      softWrap: false,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// ヒント文を必ず2行で表示する専用ウィジェット
class _HintTwoLines extends StatelessWidget {
  const _HintTwoLines();

  @override
  Widget build(BuildContext context) {
    const style = TextStyle(color: Colors.black87);
    return const Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text('CSV をドラッグ＆ドロップ、', style: style),
        Text('または「ファイルを選択」', style: style),
      ],
    );
  }
}
