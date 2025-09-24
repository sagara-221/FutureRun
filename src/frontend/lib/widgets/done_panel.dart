import 'package:flutter/material.dart';

class DonePanel extends StatelessWidget {
  final String subtitle;
  const DonePanel({super.key, required this.subtitle});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 960),
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(vertical: 28, horizontal: 24),
          decoration: BoxDecoration(
            color: const Color(0xFFECFDF5),
            borderRadius: BorderRadius.circular(18),
            boxShadow: const [
              BoxShadow(
                  color: Color(0x1F000000),
                  blurRadius: 24,
                  offset: Offset(0, 10))
            ],
          ),
          child: Column(
            children: [
              const CircleAvatar(
                radius: 24,
                backgroundColor: Color(0xFF22C55E),
                child: Icon(Icons.check, color: Colors.white, size: 28),
              ),
              const SizedBox(height: 12),
              Text('戦略分析完了！',
                  style: Theme.of(context)
                      .textTheme
                      .titleLarge
                      ?.copyWith(fontWeight: FontWeight.w800)),
              const SizedBox(height: 6),
              Text(subtitle, style: const TextStyle(color: Colors.black54)),
            ],
          ),
        ),
      ),
    );
  }
}
