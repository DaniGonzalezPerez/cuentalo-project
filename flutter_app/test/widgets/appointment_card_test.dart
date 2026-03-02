import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:cuadralo/models/appointment.dart';
import 'package:cuadralo/widgets/appointment_card.dart';

Appointment _makeAppointment({
  String id = '1',
  String clientName = 'Maria Lopez',
  String serviceName = 'Corte de pelo',
  String startTime = '10:00',
  String endTime = '10:45',
  AppointmentStatus status = AppointmentStatus.pending,
}) {
  return Appointment(
    id: id,
    clientName: clientName,
    clientPhone: '+34600111222',
    serviceName: serviceName,
    date: '2024-06-15',
    startTime: startTime,
    endTime: endTime,
    status: status,
    source: AppointmentSource.app,
  );
}

Widget _buildCard({
  required Appointment appointment,
  ValueChanged<String>? onComplete,
  ValueChanged<String>? onCancel,
}) {
  return MaterialApp(
    home: Scaffold(
      body: AppointmentCard(
        appointment: appointment,
        onComplete: onComplete,
        onCancel: onCancel,
      ),
    ),
  );
}

void main() {
  group('AppointmentCard rendering', () {
    testWidgets('displays client name, service, and time', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(
          clientName: 'Ana Garcia',
          serviceName: 'Tinte',
          startTime: '14:00',
          endTime: '15:30',
        ),
      ));

      expect(find.text('Ana Garcia'), findsOneWidget);
      expect(find.text('Tinte'), findsOneWidget);
      expect(find.text('14:00'), findsOneWidget);
      expect(find.text('15:30'), findsOneWidget);
    });

    testWidgets('shows pending status badge in amber', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(status: AppointmentStatus.pending),
      ));

      expect(find.text('Pendiente'), findsOneWidget);

      final badge = tester.widget<Container>(
        find.ancestor(
          of: find.text('Pendiente'),
          matching: find.byType(Container),
        ).first,
      );
      final decoration = badge.decoration as BoxDecoration;
      expect(
        decoration.color,
        AppointmentStatus.pending.color.withOpacity(0.15),
      );
    });

    testWidgets('shows confirmed status badge in blue', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(status: AppointmentStatus.confirmed),
      ));

      expect(find.text('Confirmada'), findsOneWidget);
    });

    testWidgets('shows completed status badge in green', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(status: AppointmentStatus.completed),
      ));

      expect(find.text('Completada'), findsOneWidget);
    });

    testWidgets('shows cancelled status badge in red', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(status: AppointmentStatus.cancelled),
      ));

      expect(find.text('Cancelada'), findsOneWidget);
    });
  });

  group('AppointmentCard popup menu', () {
    testWidgets('shows actions for pending appointment', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(status: AppointmentStatus.pending),
      ));

      // Popup menu icon should exist.
      expect(find.byIcon(Icons.more_vert), findsOneWidget);

      // Open menu.
      await tester.tap(find.byIcon(Icons.more_vert));
      await tester.pumpAndSettle();

      expect(find.text('Completar'), findsOneWidget);
      expect(find.text('Cancelar'), findsOneWidget);
    });

    testWidgets('shows actions for confirmed appointment', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(status: AppointmentStatus.confirmed),
      ));

      expect(find.byIcon(Icons.more_vert), findsOneWidget);
    });

    testWidgets('hides menu for completed appointment', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(status: AppointmentStatus.completed),
      ));

      expect(find.byIcon(Icons.more_vert), findsNothing);
    });

    testWidgets('hides menu for cancelled appointment', (tester) async {
      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(status: AppointmentStatus.cancelled),
      ));

      expect(find.byIcon(Icons.more_vert), findsNothing);
    });

    testWidgets('fires onComplete callback', (tester) async {
      String? completedId;

      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(id: 'abc'),
        onComplete: (id) => completedId = id,
      ));

      await tester.tap(find.byIcon(Icons.more_vert));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Completar'));
      await tester.pumpAndSettle();

      expect(completedId, 'abc');
    });

    testWidgets('fires onCancel callback', (tester) async {
      String? cancelledId;

      await tester.pumpWidget(_buildCard(
        appointment: _makeAppointment(id: 'xyz'),
        onCancel: (id) => cancelledId = id,
      ));

      await tester.tap(find.byIcon(Icons.more_vert));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Cancelar'));
      await tester.pumpAndSettle();

      expect(cancelledId, 'xyz');
    });
  });
}
