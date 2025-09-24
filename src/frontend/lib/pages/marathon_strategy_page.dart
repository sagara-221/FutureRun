import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';

import '../api/api_client.dart';
import '../models/gen_phase.dart';
import '../models/race.dart';
import '../widgets/time_inputs.dart';
import '../widgets/section_label.dart';
import '../widgets/csv_drop_area.dart';
import '../widgets/loading_panel.dart';
import '../widgets/done_panel.dart';
import '../widgets/important_point_card.dart';
import '../widgets/race_description_box.dart';
import '../widgets/gpx_google_map.dart'; 
import 'package:url_launcher/url_launcher.dart';

class MarathonStrategyPage extends StatefulWidget {
  const MarathonStrategyPage({super.key});
  @override
  State<MarathonStrategyPage> createState() => _MarathonStrategyPageState();
}

class _MarathonStrategyPageState extends State<MarathonStrategyPage> {
  final _api = ApiClient();

  final _hoursCtrl = TextEditingController(text: '3');
  final _minsCtrl = TextEditingController(text: '30');
  final _purposeCtrl = TextEditingController();
  final _pastExpOptions = const ['なし', '1〜2回', '3〜5回', '6〜9回', 'それ以上'];
  String? _pastExperience;

  Uint8List? _csvBytes;
  String? _csvName;

  List<Race> _races = [];
  String? _selectedRaceId;
  String? _selectedRaceName;

  int get _hours => int.tryParse(_hoursCtrl.text) ?? 0;
  int get _mins => ((int.tryParse(_minsCtrl.text) ?? 0).clamp(0, 59)).toInt();

  GenPhase _phase = GenPhase.idle;
  String _statusText = '';
  String? _jobId;

  List<ImportantPoint> _points = [];
  List<PointWithVideo> _items = [];
  final Map<String, VideoPlayerController> _videoControllers = {};

  @override
  void initState() {
    super.initState();
    _fetchRaces();
  }

  @override
  void dispose() {
    _hoursCtrl.dispose();
    _minsCtrl.dispose();
    _purposeCtrl.dispose();
    for (final c in _videoControllers.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _fetchRaces() async {
    try {
      final races = await _api.fetchRaces();
      setState(() => _races = races.map((r) => Race.fromJson(r)).toList());
    } catch (e) {
      _snack('大会一覧の取得に失敗: $e');
    }
  }

  String? _selectedRaceDescription() {
    if (_selectedRaceId == null) return null;
    try {
      final r = _races.firstWhere((e) => e.id == _selectedRaceId);
      final desc = r.description;
      if (desc == null || desc.trim().isEmpty) return null;
      return desc.trim();
    } catch (_) {
      return null;
    }
  }

  String? _selectedRaceGpxUrl() {
    if (_selectedRaceId == null) return null;
    try {
      final r = _races.firstWhere((e) => e.id == _selectedRaceId);
      final u = r.gpxUrl;
      if (u == null || u.trim().isEmpty) return null;
      return u.trim();
    } catch (_) {
      return null;
    }
  }

  Future<void> _onGeneratePressed() async {
    if (_selectedRaceId == null) {
      _snack('大会を選択してください');
      return;
    }
    FocusScope.of(context).unfocus();

    for (final c in _videoControllers.values) {
      c.dispose();
    }
    _videoControllers.clear();

    setState(() {
      _items = [];
      _points = [];
      _phase = GenPhase.starting;
      _statusText = 'リクエスト送信中…';
    });

    try {
      final jobId = await _api.startGenerate(
        raceId: _selectedRaceId!,
        targetPace:
            '${_hours.toString().padLeft(2, '0')}:${_mins.toString().padLeft(2, '0')}:00',
        pastExperience: _pastExperience,
        videoPurpose:
            _purposeCtrl.text.trim().isEmpty ? null : _purposeCtrl.text.trim(),
        runningCsvBytes: _csvBytes,
        runningCsvFilename: _csvName,
      );
      setState(() {
        _jobId = jobId;
        _phase = GenPhase.keypointsPolling;
        _statusText = '重要地点情報の準備を確認中…';
      });

      // ── 先に重要地点を取得 ──
      while (mounted) {
        final ready = await _api.areKeypointsCompleted(jobId);
        if (ready) break;
        setState(() => _statusText = '重要地点情報を計算中…');
        await Future.delayed(const Duration(seconds: 5));
      }

      final points = await _api.fetchImportantPoints(jobId);
      setState(() {
        _points = points;
        // ★ 重要地点は先に表示する
        _phase = GenPhase.videoPolling;
        _statusText = '動画生成中…（重要地点表示済み）';
      });

      // ── 動画生成待ち ──
      while (mounted) {
        final done = await _api.isVideoCompleted(jobId);
        if (done) break;
        await Future.delayed(const Duration(seconds: 5));
      }

      final videos = await _api.fetchVideos(jobId);
      final videoMap = {for (final v in videos) v.pointId: v.url};
      final items = points
          .map((p) => PointWithVideo(point: p, videoUrl: videoMap[p.pointId]))
          .toList();

      setState(() {
        _items = items;
        _phase = GenPhase.finished;
        _statusText = '生成完了';
      });

      await _initVideoControllers(items);
    } catch (e) {
      setState(() {
        _phase = GenPhase.error;
        _statusText = 'エラーが発生しました';
      });
      _snack('エラー: $e');
    }
  }

  Future<void> _initVideoControllers(List<PointWithVideo> items) async {
    for (final it in items) {
      final url = it.videoUrl;
      if (url == null || url.isEmpty) continue;
      final c = VideoPlayerController.networkUrl(Uri.parse(url));
      await c.initialize();
      _videoControllers[it.pointId] = c;
    }
    setState(() {});
    if (_items.isNotEmpty) {
      final first = _items.firstWhere(
        (e) => _videoControllers.containsKey(e.pointId),
        orElse: () => _items.first,
      );
      final c = _videoControllers[first.pointId];
      if (c != null) c.play();
    }
  }

  void _snack(String msg) {
    ScaffoldMessenger.of(context)
      ..clearSnackBars()
      ..showSnackBar(SnackBar(content: Text(msg)));
  }

  int _loadingStepIndex() {
    switch (_phase) {
      case GenPhase.starting:
      case GenPhase.keypointsPolling:
        return 0;
      case GenPhase.videoPolling:
        return 1;
      case GenPhase.finished:
        return 2;
      case GenPhase.idle:
      case GenPhase.error:
        return 0;
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;

    return Scaffold(
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 28),
          child: Column(
            children: [
              // ── ヘッダー部分 ──
              LayoutBuilder(
                builder: (context, cons) {
                  final isNarrow = cons.maxWidth < 720;
                  final double logoSize = isNarrow ? 96 : 112;
                  final scheme = Theme.of(context).colorScheme;
                  final titleStyle = Theme.of(context)
                      .textTheme
                      .headlineMedium
                      ?.copyWith(
                          fontWeight: FontWeight.w800,
                          color: scheme.onSurface);
                  final subtitleStyle = Theme.of(context)
                      .textTheme
                      .bodyLarge
                      ?.copyWith(color: Colors.black54);

                  Widget twoLineText({TextAlign align = TextAlign.start}) =>
                      Column(
                        crossAxisAlignment: align == TextAlign.center
                            ? CrossAxisAlignment.center
                            : CrossAxisAlignment.start,
                        children: [
                          Text('Future Run',
                              style: titleStyle, textAlign: align),
                          const SizedBox(height: 6),
                          Text(
                            'AIがあなた専用のマラソン攻略プランを検討します',
                            style: subtitleStyle,
                            textAlign: align,
                          ),
                        ],
                      );

                  if (isNarrow) {
                    return Column(
                      children: [
                        ClipRRect(
                          borderRadius: BorderRadius.circular(10),
                          child: Image.network(
                            'icons/raw_clip256.png',
                            width: logoSize,
                            height: logoSize,
                            fit: BoxFit.contain,
                            filterQuality: FilterQuality.high,
                          ),
                        ),
                        const SizedBox(height: 12),
                        twoLineText(align: TextAlign.center),
                      ],
                    );
                  }

                  return Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      ClipRRect(
                        borderRadius: BorderRadius.circular(10),
                        child: Image.network(
                          'icons/raw_clip256.png',
                          width: logoSize,
                          height: logoSize,
                          fit: BoxFit.contain,
                          filterQuality: FilterQuality.high,
                        ),
                      ),
                      const SizedBox(width: 20),
                      Flexible(child: twoLineText()),
                    ],
                  );
                },
              ),
              const SizedBox(height: 28),

              // 入力UI
              _buildInputCard(context),

              const SizedBox(height: 24),

              // ── 上部の進捗エリア（Loading か Done に切り替え） ──
              if (_phase == GenPhase.starting ||
                  _phase == GenPhase.keypointsPolling ||
                  _phase == GenPhase.videoPolling)
                LoadingPanel(
                  stepIndex: _loadingStepIndex(),
                  text: _statusText,
                )
              else if (_phase == GenPhase.finished)
                DonePanel(
                  subtitle:
                      '${_selectedRaceName ?? '—'}・目標時間 ${_hours}:${_mins.toString().padLeft(2, '0')}',
                ),

              const SizedBox(height: 16),

              // ── 重要地点リスト ──
              if (_points.isNotEmpty) _buildImportantPointsList(),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildInputCard(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final disabled = _phase == GenPhase.starting ||
        _phase == GenPhase.keypointsPolling ||
        _phase == GenPhase.videoPolling;

    return IgnorePointer(
      ignoring: disabled,
      child: Opacity(
        opacity: disabled ? 0.6 : 1.0,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 960),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 24),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(18),
                boxShadow: const [
                  BoxShadow(
                      color: Color(0x1F000000),
                      blurRadius: 24,
                      offset: Offset(0, 10))
                ],
              ),
              child: LayoutBuilder(builder: (context, c) {
                final isNarrow = c.maxWidth < 720;

                Widget left() => Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const SectionLabel('大会選択'),
                        DropdownButtonFormField<String>(
                          value: _selectedRaceId,
                          hint: const Text('大会を選択してください'),
                          items: _races
                              .map((r) => DropdownMenuItem(
                                  value: r.id, child: Text(r.name)))
                              .toList(),
                          onChanged: (v) {
                            final race = _races.firstWhere((e) => e.id == v,
                                orElse: () => _races.first);
                            setState(() {
                              _selectedRaceId = v;
                              _selectedRaceName = race.name;
                            });
                          },
                        ),
                        const SizedBox(height: 10),
                        RaceDescriptionBox(
                          description: _selectedRaceDescription(),
                        ),
                        Builder(builder: (_) {
                          final gpx = _selectedRaceGpxUrl();
                          if (gpx == null) return const SizedBox.shrink();
                          return Padding(
                            padding: const EdgeInsets.only(top: 12),
                            child: ClipRRect(
                              borderRadius: BorderRadius.circular(12),
                              child: GpxGoogleMap(
                                gpxUrl: gpx,
                                height: 300,
                                showStartEndMarkers: true,
                                strokeWidth: 5,
                              ),
                            ),
                          );
                        }),
                      ],
                    );

                Widget right() => Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const SectionLabel('目標完走時間'),
                        TimeInputs(
                          hoursCtrl: _hoursCtrl,
                          minsCtrl: _minsCtrl,
                          onChanged: () => setState(() {}),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          '目標時間: ${_hours}時間${_mins.toString().padLeft(2, '0')}分',
                          style: const TextStyle(color: Colors.black54),
                        ),
                        const SizedBox(height: 16),

                        const SectionLabel('動画の目的（任意・自由記述）'),
                        TextField(
                          controller: _purposeCtrl,
                          maxLines: 2,
                          decoration: const InputDecoration(
                            hintText: '例）観光地中心で見たい / 風の状況を確認したい など',
                          ),
                        ),
                        const SizedBox(height: 16),

                        const SectionLabel('過去のレース経験（任意）'),
                        DropdownButtonFormField<String>(
                          value: _pastExperience,
                          hint: const Text('選択してください'),
                          items: _pastExpOptions
                              .map((e) =>
                                  DropdownMenuItem(value: e, child: Text(e)))
                              .toList(),
                          onChanged: (v) => setState(() => _pastExperience = v),
                        ),
                        const SizedBox(height: 16),
                        Row(
                          children: [
                            const SectionLabel('ランニングデータ（CSV・任意／ドラッグ＆ドロップ可）'),
                            const SizedBox(width: 6),
                            Tooltip(
                              message:
                                  'Garmin などのランニングウォッチからエクスポートした CSV データも利用できます。\n'
                                  'クリックすると Garmin サポートページを開きます。',
                              child: InkWell(
                                onTap: () async {
                                  final url = Uri.parse(
                                      'https://support.garmin.com/ja-JP/?faq=W1TvTPW8JZ6LfJSfK512Q8');
                                  if (await canLaunchUrl(url)) {
                                    await launchUrl(url, mode: LaunchMode.externalApplication);
                                  }
                                },
                                child: const Icon(Icons.info_outline,
                                    size: 18, color: Colors.black54),
                              ),
                            ),
                          ],
                        ),

                        CsvDropArea(
                          fileName: _csvName,
                          onPick: (bytes, name) {
                            setState(() {
                              _csvBytes = bytes;
                              _csvName = name;
                            });
                          },
                          onClear: () {
                            setState(() {
                              _csvBytes = null;
                              _csvName = null;
                            });
                          },
                        ),
                      ],
                    );

                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (isNarrow) ...[
                      left(),
                      const SizedBox(height: 14),
                      right(),
                    ] else
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Expanded(flex: 45, child: left()),
                          const SizedBox(width: 24),
                          Expanded(flex: 55, child: right()),
                        ],
                      ),
                    const SizedBox(height: 22),
                    Align(
                      alignment: Alignment.center,
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 24, vertical: 14),
                          backgroundColor: scheme.primary,
                          foregroundColor: scheme.onPrimary,
                          shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(14)),
                          elevation: 2,
                        ),
                        icon: const Icon(Icons.play_circle_fill),
                        label: const Text('戦略を生成',
                            style: TextStyle(fontWeight: FontWeight.w600)),
                        onPressed: disabled ? null : _onGeneratePressed,
                      ),
                    ),
                  ],
                );
              }),
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildImportantPointsList() {
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 960),
        child: Column(
          children: [
            Text(
              '重要ポイント${_points.length}地点',
              style: Theme.of(context)
                  .textTheme
                  .titleLarge
                  ?.copyWith(fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: 8),
            ...List.generate(_points.length, (i) {
              final point = _points[i];
              final controller = _videoControllers[point.pointId];
              return ImportantPointCard(
                index: i + 1,
                point: point,
                controller: controller, // nullなら「動画準備中」と表示
              );
            }),
          ],
        ),
      ),
    );
  }
}
