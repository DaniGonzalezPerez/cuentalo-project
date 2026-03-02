import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../core/api_client.dart';
import '../core/auth_provider.dart';
import '../core/constants.dart';
import '../models/appointment.dart';
import '../models/service.dart';

/// Immutable state for the appointments screen.
class AppointmentsState {
  final List<Appointment> appointments;
  final DateTime selectedDate;
  final bool isLoading;
  final String? error;

  const AppointmentsState({
    this.appointments = const [],
    required this.selectedDate,
    this.isLoading = false,
    this.error,
  });

  AppointmentsState copyWith({
    List<Appointment>? appointments,
    DateTime? selectedDate,
    bool? isLoading,
    String? error,
    bool clearError = false,
  }) {
    return AppointmentsState(
      appointments: appointments ?? this.appointments,
      selectedDate: selectedDate ?? this.selectedDate,
      isLoading: isLoading ?? this.isLoading,
      error: clearError ? null : (error ?? this.error),
    );
  }
}

/// Notifier that manages appointment state, fetching from the API and
/// merging real-time WebSocket events.
class AppointmentsNotifier extends StateNotifier<AppointmentsState> {
  final ApiClient _apiClient;
  final String Function() _getBusinessId;

  AppointmentsNotifier({
    required ApiClient apiClient,
    required String Function() getBusinessId,
  })  : _apiClient = apiClient,
        _getBusinessId = getBusinessId,
        super(AppointmentsState(selectedDate: DateTime.now()));

  static final _dateFormat = DateFormat('yyyy-MM-dd');

  /// Fetch appointments for [date] from the API.
  /// Also fetches the services list to resolve service names.
  Future<void> fetchForDate(DateTime date) async {
    final bid = _getBusinessId();
    if (bid.isEmpty) return;

    state = state.copyWith(
      selectedDate: date,
      isLoading: true,
      clearError: true,
    );

    try {
      final dateStr = _dateFormat.format(date);

      // Fetch appointments and services in parallel.
      final results = await Future.wait([
        _apiClient.request<dynamic>(
          ApiPaths.appointments(bid),
          queryParameters: {'date': dateStr},
        ),
        _apiClient.request<dynamic>(ApiPaths.services(bid)),
      ]);

      // Build service lookup map.
      final servicesData = results[1].data as List<dynamic>;
      final serviceMap = <String, Service>{};
      for (final s in servicesData) {
        final svc = Service.fromJson(s as Map<String, dynamic>);
        serviceMap[svc.id] = svc;
      }

      final data = results[0].data as List<dynamic>;
      final appointments = data.map((e) {
        final appt = Appointment.fromJson(e as Map<String, dynamic>);
        // Resolve service name from the lookup map.
        if (appt.serviceId != null && serviceMap.containsKey(appt.serviceId)) {
          return appt.copyWith(serviceName: serviceMap[appt.serviceId]!.name);
        }
        return appt;
      }).toList()
        ..sort((a, b) => a.startTime.compareTo(b.startTime));

      state = state.copyWith(
        appointments: appointments,
        isLoading: false,
      );
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, error: e.message);
    }
  }

  /// Cancel an appointment by its [id].
  Future<void> cancelAppointment(String id) async {
    try {
      await _apiClient.request<dynamic>(
        '/appointments/$id/cancel',
        method: 'PATCH',
      );
      _updateStatus(id, AppointmentStatus.cancelled);
    } on ApiException catch (e) {
      state = state.copyWith(error: e.message);
    }
  }

  /// Mark an appointment as completed by its [id].
  Future<void> completeAppointment(String id) async {
    try {
      await _apiClient.request<dynamic>(
        '/appointments/$id/complete',
        method: 'PATCH',
      );
      _updateStatus(id, AppointmentStatus.completed);
    } on ApiException catch (e) {
      state = state.copyWith(error: e.message);
    }
  }

  /// Merge a WebSocket event into the local state.
  ///
  /// Supported event types:
  /// - `new_appointment`: adds the appointment if it matches the selected date.
  /// - `cancelled`: updates the appointment status to cancelled.
  /// - `completed`: updates the appointment status to completed.
  void mergeWebSocketEvent(String event, Map<String, dynamic> data) {
    switch (event) {
      case 'new_appointment':
        final appointment = Appointment.fromJson(data);
        final selectedStr = _dateFormat.format(state.selectedDate);
        if (appointment.date == selectedStr) {
          final updated = [...state.appointments, appointment]
            ..sort((a, b) => a.startTime.compareTo(b.startTime));
          state = state.copyWith(appointments: updated);
        }
      case 'cancelled':
        final id = data['id'] as String;
        _updateStatus(id, AppointmentStatus.cancelled);
      case 'completed':
        final id = data['id'] as String;
        _updateStatus(id, AppointmentStatus.completed);
    }
  }

  void _updateStatus(String id, AppointmentStatus status) {
    final updated = state.appointments.map((a) {
      if (a.id == id) return a.copyWith(status: status);
      return a;
    }).toList();
    state = state.copyWith(appointments: updated);
  }
}

// ---------------------------------------------------------------------------
// Riverpod provider
// ---------------------------------------------------------------------------

final appointmentsProvider =
    StateNotifierProvider<AppointmentsNotifier, AppointmentsState>((ref) {
  final apiClient = ref.watch(apiClientProvider);
  return AppointmentsNotifier(
    apiClient: apiClient,
    getBusinessId: () =>
        ref.read(authNotifierProvider.notifier).businessId ?? '',
  );
});
