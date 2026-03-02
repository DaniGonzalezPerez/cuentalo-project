/// A single available time slot returned by the availability endpoint.
class AvailableSlot {
  final String startTime;
  final String endTime;

  const AvailableSlot({
    required this.startTime,
    required this.endTime,
  });

  factory AvailableSlot.fromJson(Map<String, dynamic> json) {
    return AvailableSlot(
      startTime: json['start_time'] as String,
      endTime: json['end_time'] as String,
    );
  }

  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      other is AvailableSlot &&
          other.startTime == startTime &&
          other.endTime == endTime;

  @override
  int get hashCode => Object.hash(startTime, endTime);
}
