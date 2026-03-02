import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/auth_provider.dart';
import 'package:cuadralo/models/appointment.dart';
import 'package:cuadralo/providers/appointments_provider.dart';
import 'package:cuadralo/screens/agenda_screen.dart';

/// Stub [AppointmentsNotifier] that exposes state directly without API calls.
class _StubAppointmentsNotifier extends AppointmentsNotifier {
  _StubAppointmentsNotifier(AppointmentsState initial)
      : super(apiClient: _NoOpApiClient()) {
    state = initial;
  }

  DateTime? lastFetchDate;

  @override
  Future<void> fetchForDate(DateTime date) async {
    lastFetchDate = date;
    state = state.copyWith(selectedDate: date);
  }

  @override
  Future<void> cancelAppointment(String id) async {}

  @override
  Future<void> completeAppointment(String id) async {}
}

class _NoOpApiClient extends ApiClient {
  _NoOpApiClient() : super(baseUrl: 'http://localhost');
}

Widget _buildTestWidget({
  required _StubAppointmentsNotifier notifier,
}) {
  return ProviderScope(
    overrides: [
      appointmentsProvider.overrideWith((_) => notifier),
      authNotifierProvider.overrideWith(
        (_) => _StubAuthNotifier(AuthState.authenticated),
      ),
    ],
    child: const MaterialApp(
      home: AgendaScreen(),
    ),
  );
}

/// Stub [AuthNotifier] to satisfy the provider dependency.
class _StubAuthNotifier extends AuthNotifier {
  _StubAuthNotifier(AuthState initial)
      : super(apiClient: _NoOpApiClient()) {
    state = initial;
  }

  @override
  Future<void> login(String email, String password) async {}

  @override
  Future<void> logout() async {}

  @override
  Future<void> checkAuth() async {}

  @override
  Future<void> refreshToken() async {}
}

Appointment _makeAppointment({
  String id = '1',
  String clientName = 'Maria Lopez',
  String startTime = '10:00',
  String endTime = '10:45',
  AppointmentStatus status = AppointmentStatus.pending,
}) {
  return Appointment(
    id: id,
    clientName: clientName,
    clientPhone: '+34600111222',
    serviceName: 'Corte de pelo',
    date: '2024-06-15',
    startTime: startTime,
    endTime: endTime,
    status: status,
    source: AppointmentSource.app,
  );
}

void main() {
  setUpAll(() async {
    await initializeDateFormatting('es');
  });

  group('AgendaScreen empty state', () {
    testWidgets('shows empty message when no appointments', (tester) async {
      final notifier = _StubAppointmentsNotifier(
        AppointmentsState(
          selectedDate: DateTime(2024, 6, 15),
          appointments: [],
        ),
      );

      await tester.pumpWidget(_buildTestWidget(notifier: notifier));
      await tester.pumpAndSettle();

      expect(find.text('No hay citas para este dia'), findsOneWidget);
      expect(find.byIcon(Icons.event_busy), findsOneWidget);
    });

    testWidgets('shows FAB with Nueva cita label', (tester) async {
      final notifier = _StubAppointmentsNotifier(
        AppointmentsState(
          selectedDate: DateTime(2024, 6, 15),
          appointments: [],
        ),
      );

      await tester.pumpWidget(_buildTestWidget(notifier: notifier));
      await tester.pumpAndSettle();

      expect(find.text('Nueva cita'), findsOneWidget);
    });
  });

  group('AgendaScreen date navigation', () {
    testWidgets('navigates to next day on right arrow tap', (tester) async {
      final notifier = _StubAppointmentsNotifier(
        AppointmentsState(
          selectedDate: DateTime(2024, 6, 15),
          appointments: [],
        ),
      );

      await tester.pumpWidget(_buildTestWidget(notifier: notifier));
      await tester.pumpAndSettle();

      await tester.tap(find.byIcon(Icons.chevron_right));
      await tester.pumpAndSettle();

      expect(notifier.lastFetchDate, DateTime(2024, 6, 16));
    });

    testWidgets('navigates to previous day on left arrow tap', (tester) async {
      final notifier = _StubAppointmentsNotifier(
        AppointmentsState(
          selectedDate: DateTime(2024, 6, 15),
          appointments: [],
        ),
      );

      await tester.pumpWidget(_buildTestWidget(notifier: notifier));
      await tester.pumpAndSettle();

      await tester.tap(find.byIcon(Icons.chevron_left));
      await tester.pumpAndSettle();

      expect(notifier.lastFetchDate, DateTime(2024, 6, 14));
    });
  });

  group('AgendaScreen with appointments', () {
    testWidgets('renders appointment cards from state', (tester) async {
      final notifier = _StubAppointmentsNotifier(
        AppointmentsState(
          selectedDate: DateTime(2024, 6, 15),
          appointments: [
            _makeAppointment(id: '1', clientName: 'Ana Garcia'),
            _makeAppointment(id: '2', clientName: 'Carlos Ruiz'),
          ],
        ),
      );

      await tester.pumpWidget(_buildTestWidget(notifier: notifier));
      await tester.pumpAndSettle();

      expect(find.text('Ana Garcia'), findsOneWidget);
      expect(find.text('Carlos Ruiz'), findsOneWidget);
    });

    testWidgets('shows loading indicator during fetch', (tester) async {
      final notifier = _StubAppointmentsNotifier(
        AppointmentsState(
          selectedDate: DateTime(2024, 6, 15),
          isLoading: true,
        ),
      );

      await tester.pumpWidget(_buildTestWidget(notifier: notifier));
      await tester.pump();

      expect(find.byType(CircularProgressIndicator), findsOneWidget);
    });

    testWidgets('shows error state with retry button', (tester) async {
      final notifier = _StubAppointmentsNotifier(
        AppointmentsState(
          selectedDate: DateTime(2024, 6, 15),
          error: 'Sin conexion a internet',
        ),
      );

      await tester.pumpWidget(_buildTestWidget(notifier: notifier));
      await tester.pumpAndSettle();

      expect(find.text('Sin conexion a internet'), findsOneWidget);
      expect(find.text('Reintentar'), findsOneWidget);
    });
  });
}
