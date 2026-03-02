import 'package:flutter/material.dart';

/// Possible statuses for an appointment.
enum AppointmentStatus {
  pending,
  confirmed,
  completed,
  cancelled;

  /// Spanish display name.
  String get displayName {
    switch (this) {
      case AppointmentStatus.pending:
        return 'Pendiente';
      case AppointmentStatus.confirmed:
        return 'Confirmada';
      case AppointmentStatus.completed:
        return 'Completada';
      case AppointmentStatus.cancelled:
        return 'Cancelada';
    }
  }

  /// Badge color for UI rendering.
  Color get color {
    switch (this) {
      case AppointmentStatus.pending:
        return Colors.amber;
      case AppointmentStatus.confirmed:
        return Colors.blue;
      case AppointmentStatus.completed:
        return Colors.green;
      case AppointmentStatus.cancelled:
        return Colors.red;
    }
  }

  /// Parse from JSON string, defaulting to [pending] for unknown values.
  static AppointmentStatus fromString(String value) {
    return AppointmentStatus.values.firstWhere(
      (s) => s.name == value,
      orElse: () => AppointmentStatus.pending,
    );
  }
}

/// Origin channel of the appointment.
enum AppointmentSource {
  app,
  telegram,
  phone,
  manual;

  static AppointmentSource fromString(String value) {
    return AppointmentSource.values.firstWhere(
      (s) => s.name == value,
      orElse: () => AppointmentSource.app,
    );
  }
}

/// Domain model for a single appointment.
class Appointment {
  final String id;
  final String? serviceId;
  final String? clientId;
  final String clientName;
  final String clientPhone;
  final String serviceName;
  final String date;
  final String startTime;
  final String endTime;
  final AppointmentStatus status;
  final AppointmentSource source;
  final String? notes;

  const Appointment({
    required this.id,
    this.serviceId,
    this.clientId,
    required this.clientName,
    this.clientPhone = '',
    required this.serviceName,
    required this.date,
    required this.startTime,
    required this.endTime,
    required this.status,
    required this.source,
    this.notes,
  });

  /// Parse time string "HH:mm" from an ISO 8601 datetime string.
  static String _timeFromIso(String iso) {
    final dt = DateTime.parse(iso).toLocal();
    return '${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
  }

  /// Parse date string "yyyy-MM-dd" from an ISO 8601 datetime string.
  static String _dateFromIso(String iso) {
    final dt = DateTime.parse(iso).toLocal();
    return '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';
  }

  factory Appointment.fromJson(Map<String, dynamic> json) {
    // The API returns start_at/end_at (ISO datetime) rather than
    // date/start_time/end_time, and service_id/client_id rather than names.
    final startAt = json['start_at'] as String?;
    final endAt = json['end_at'] as String?;

    return Appointment(
      id: json['id'] as String,
      serviceId: json['service_id'] as String?,
      clientId: json['client_id'] as String?,
      clientName: json['client_name'] as String? ?? json['notes'] as String? ?? 'Sin cliente',
      clientPhone: json['client_phone'] as String? ?? '',
      serviceName: json['service_name'] as String? ?? 'Servicio',
      date: json['date'] as String? ?? (startAt != null ? _dateFromIso(startAt) : ''),
      startTime: json['start_time'] as String? ?? (startAt != null ? _timeFromIso(startAt) : ''),
      endTime: json['end_time'] as String? ?? (endAt != null ? _timeFromIso(endAt) : ''),
      status: AppointmentStatus.fromString(json['status'] as String? ?? ''),
      source: AppointmentSource.fromString(json['source'] as String? ?? ''),
      notes: json['notes'] as String?,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'service_id': serviceId,
      'client_id': clientId,
      'client_name': clientName,
      'client_phone': clientPhone,
      'service_name': serviceName,
      'date': date,
      'start_time': startTime,
      'end_time': endTime,
      'status': status.name,
      'source': source.name,
      'notes': notes,
    };
  }

  /// Returns a copy with the given fields replaced.
  Appointment copyWith({
    String? id,
    String? serviceId,
    String? clientId,
    String? clientName,
    String? clientPhone,
    String? serviceName,
    String? date,
    String? startTime,
    String? endTime,
    AppointmentStatus? status,
    AppointmentSource? source,
    String? notes,
  }) {
    return Appointment(
      id: id ?? this.id,
      serviceId: serviceId ?? this.serviceId,
      clientId: clientId ?? this.clientId,
      clientName: clientName ?? this.clientName,
      clientPhone: clientPhone ?? this.clientPhone,
      serviceName: serviceName ?? this.serviceName,
      date: date ?? this.date,
      startTime: startTime ?? this.startTime,
      endTime: endTime ?? this.endTime,
      status: status ?? this.status,
      source: source ?? this.source,
      notes: notes ?? this.notes,
    );
  }

  /// Whether this appointment can be actioned (completed or cancelled).
  bool get isActionable =>
      status == AppointmentStatus.pending ||
      status == AppointmentStatus.confirmed;

  @override
  bool operator ==(Object other) =>
      identical(this, other) || other is Appointment && other.id == id;

  @override
  int get hashCode => id.hashCode;
}
