import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

class TimeInputs extends StatelessWidget {
  final TextEditingController hoursCtrl;
  final TextEditingController minsCtrl;
  final VoidCallback onChanged;
  const TimeInputs({
    super.key,
    required this.hoursCtrl,
    required this.minsCtrl,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: Labeled(
            label: '時間',
            child: SpinNumberField(
              controller: hoursCtrl,
              min: 0,
              max: 99,
              maxDigits: 2,
              onChanged: onChanged,
            ),
          ),
        ),
        const Padding(
          padding: EdgeInsets.symmetric(horizontal: 10),
          child: Text(':',
              style: TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
        ),
        Expanded(
          child: Labeled(
            label: '分',
            child: SpinNumberField(
              controller: minsCtrl,
              min: 0,
              max: 59,
              maxDigits: 2,
              onChanged: onChanged,
            ),
          ),
        ),
      ],
    );
  }
}

class Labeled extends StatelessWidget {
  final String label;
  final Widget child;
  const Labeled({super.key, required this.label, required this.child});
  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Padding(
        padding: const EdgeInsets.only(bottom: 6),
        child: Text(label, style: Theme.of(context).textTheme.labelLarge),
      ),
      child,
    ]);
  }
}

class SpinNumberField extends StatelessWidget {
  final TextEditingController controller;
  final int min;
  final int max;
  final int maxDigits;
  final VoidCallback onChanged;
  const SpinNumberField({
    super.key,
    required this.controller,
    required this.min,
    required this.max,
    required this.maxDigits,
    required this.onChanged,
  });

  int _current() => int.tryParse(controller.text) ?? 0;
  void _set(int v) {
    final clamped = v.clamp(min, max);
    controller.text = clamped.toString();
    controller.selection =
        TextSelection.fromPosition(TextPosition(offset: controller.text.length));
    onChanged();
  }

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: controller,
      keyboardType: TextInputType.number,
      inputFormatters: [
        FilteringTextInputFormatter.digitsOnly,
        LengthLimitingTextInputFormatter(maxDigits),
      ],
      onChanged: (_) => onChanged(),
      decoration: InputDecoration(
        hintText: '0',
        suffixIcon: SizedBox(
          width: 36,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              InkResponse(
                radius: 18,
                onTap: () => _set(_current() + 1),
                child: const Icon(Icons.arrow_drop_up, size: 20),
              ),
              InkResponse(
                radius: 18,
                onTap: () => _set(_current() - 1),
                child: const Icon(Icons.arrow_drop_down, size: 20),
              ),
            ],
          ),
        ),
        suffixIconConstraints:
            const BoxConstraints(minWidth: 36, minHeight: 0),
      ),
    );
  }
}
