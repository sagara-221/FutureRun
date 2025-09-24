import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';

class VideoBox extends StatefulWidget {
  final VideoPlayerController? controller;
  const VideoBox({super.key, required this.controller});

  @override
  State<VideoBox> createState() => _VideoBoxState();
}

class _VideoBoxState extends State<VideoBox> {
  bool _isInOverlay = false;

  void _togglePlay(VideoPlayerController c) async {
    if (c.value.isPlaying) {
      await c.pause();
    } else {
      await c.play();
    }
    if (mounted) setState(() {}); // 通常表示側のUI更新（残してOK）
  }

  // ★ 共通：コントローラを監視してUIを更新
  Widget _buildControls(VideoPlayerController c) {
    return AnimatedBuilder(
      animation: c, // 再生状態の変化で自動ビルド
      builder: (context, _) {
        final playing = c.value.isPlaying;
        return _BottomControls(
          isPlaying: playing,
          onPlayPause: () => _togglePlay(c),
          onReplay10: () async {
            final p = c.value.position - const Duration(seconds: 10);
            await c.seekTo(p < Duration.zero ? Duration.zero : p);
          },
        );
      },
    );
  }

  Future<void> _openExpanded(BuildContext context) async {
    final c = widget.controller;
    if (c == null || !c.value.isInitialized) return;

    setState(() => _isInOverlay = true);

    await showGeneralDialog(
      context: context,
      barrierDismissible: true,
      barrierLabel: 'close',
      barrierColor: Colors.black87.withOpacity(0.6),
      pageBuilder: (ctx, _, __) {
        final ar = (c.value.aspectRatio == 0) ? 16 / 9 : c.value.aspectRatio;
        return SafeArea(
          child: Material(
            color: Colors.transparent,
            child: LayoutBuilder(
              builder: (ctx, cons) {
                final maxW = cons.maxWidth * 0.95;
                final maxH = cons.maxHeight * 0.95;
                double w = maxW, h = w / ar;
                if (h > maxH) {
                  h = maxH;
                  w = h * ar;
                }
                return Stack(
                  children: [
                    Center(
                      child: Container(
                        width: w,
                        height: h,
                        clipBehavior: Clip.antiAlias,
                        decoration: BoxDecoration(
                          color: const Color(0xFF0E1326),
                          borderRadius: BorderRadius.circular(14),
                          boxShadow: const [
                            BoxShadow(
                              color: Colors.black38,
                              blurRadius: 24,
                              offset: Offset(0, 12),
                            ),
                          ],
                        ),
                        child: Stack(
                          children: [
                            // ★ 映像本体
                            VideoPlayer(c),
                            // ★ 再生UI（コントローラ監視で更新）
                            Align(
                              alignment: Alignment.bottomCenter,
                              child: _buildControls(c),
                            ),
                          ],
                        ),
                      ),
                    ),
                    Positioned(
                      top: 12,
                      right: 12,
                      child: _RoundIconButton(
                        icon: Icons.close,
                        onTap: () => Navigator.of(ctx).maybePop(),
                      ),
                    ),
                  ],
                );
              },
            ),
          ),
        );
      },
    );

    if (mounted) setState(() => _isInOverlay = false);
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    final aspect = c?.value.aspectRatio ?? 16 / 9;
    final canShowVideo = c != null && c.value.isInitialized && !_isInOverlay;

    return AspectRatio(
      aspectRatio: aspect,
      child: Container(
        clipBehavior: Clip.antiAlias,
        decoration: BoxDecoration(
          color: const Color(0xFFEEF2FF),
          borderRadius: BorderRadius.circular(12),
        ),
        child: !canShowVideo
            ? Stack(
                children: [
                  const Positioned.fill(child: SizedBox()),
                  if (c != null && c.value.isInitialized)
                    Positioned(
                      top: 6,
                      right: 6,
                      child: _RoundIconButton(
                        icon: Icons.open_in_full,
                        onTap: () => _openExpanded(context),
                      ),
                    ),
                ],
              )
            : Stack(
                children: [
                  VideoPlayer(c),
                  Positioned(
                    top: 6,
                    right: 6,
                    child: _RoundIconButton(
                      icon: Icons.open_in_full,
                      onTap: () => _openExpanded(context),
                    ),
                  ),
                  Align(
                    alignment: Alignment.bottomCenter,
                    // ★ 通常表示側でも同じく監視して更新
                    child: _buildControls(c),
                  ),
                ],
              ),
      ),
    );
  }
}

/* ---- 丸ボタン ---- */
class _RoundIconButton extends StatelessWidget {
  final IconData icon;
  final VoidCallback? onTap;
  const _RoundIconButton({required this.icon, this.onTap});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white,
      shape: const CircleBorder(),
      elevation: 2,
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(6),
          child: Icon(icon, size: 18, color: Colors.black87),
        ),
      ),
    );
  }
}

/* ---- 再生/巻き戻し10秒 ---- */
class _BottomControls extends StatelessWidget {
  final VoidCallback onPlayPause;
  final VoidCallback onReplay10;
  final bool isPlaying;
  const _BottomControls({
    required this.onPlayPause,
    required this.onReplay10,
    required this.isPlaying,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      color: Colors.black26,
      padding: const EdgeInsets.symmetric(horizontal: 6),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          IconButton(
            icon: Icon(isPlaying ? Icons.pause : Icons.play_arrow,
                color: Colors.white),
            onPressed: onPlayPause,
          ),
          IconButton(
            icon: const Icon(Icons.replay_10, color: Colors.white),
            onPressed: onReplay10,
          ),
        ],
      ),
    );
  }
}
