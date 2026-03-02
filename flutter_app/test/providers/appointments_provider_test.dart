import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/models/appointment.dart';
import 'package:cuadralo/providers/appointments_provider.dart';

@GenerateMocks([ApiClient])
import 'appointments_provider_test.mocks.dart';

Map<String, dynamic> _sampleJson({
  String id = '1',
  String clientName = 'Maria Lopez',
  String status = 'pending',
  String date = '2024-06-15',
  String startTime = '10:00',
  String endTime = '10:45',
}) {
  return {
    'id': id,
    'client_name': clientName,
    'client_phone': '+34600111222',
    'service_name': 'Corte de pelo',
    'date': date,
    'start_time': startTime,
    'end_time': endTime,
    'status': status,
    'source': 'app',
  };
}

void main() {
  late MockApiClient mockApiClient;
  late AppointmentsNotifier notifier;

  setUp(() {
    mockApiClient = MockApiClient();
    notifier = AppointmentsNotifier(apiClient: mockApiClient);
  });

  group('AppointmentsNotifier.fetchForDate', () {
    test('sets appointments on successful fetch', () async {
      final date = DateTime(2024, 6, 15);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-06-15'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: [
              _sampleJson(id: '1', startTime: '11:00'),
              _sampleJson(id: '2', startTime: '09:00'),
            ],
            statusCode: 200,
          ));

      await notifier.fetchForDate(date);

      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, isNull);
      expect(notifier.state.appointments, hasLength(2));
      // Sorted by start_time: 09:00 first, 11:00 second.
      expect(notifier.state.appointments[0].id, '2');
      expect(notifier.state.appointments[1].id, '1');
    });

    test('sets error on API failure', () async {
      final date = DateTime(2024, 6, 15);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-06-15'},
      )).thenThrow(
        const ApiException(message: 'Sin conexion a internet'),
      );

      await notifier.fetchForDate(date);

      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, 'Sin conexion a internet');
      expect(notifier.state.appointments, isEmpty);
    });

    test('updates selectedDate', () async {
      final date = DateTime(2024, 7, 20);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-07-20'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: <dynamic>[],
            statusCode: 200,
          ));

      await notifier.fetchForDate(date);

      expect(notifier.state.selectedDate, date);
    });
  });

  group('AppointmentsNotifier.cancelAppointment', () {
    test('updates appointment status to cancelled', () async {
      // Pre-populate state with one appointment.
      final date = DateTime(2024, 6, 15);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-06-15'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: [_sampleJson(id: 'a1', status: 'pending')],
            statusCode: 200,
          ));
      await notifier.fetchForDate(date);

      when(mockApiClient.request<dynamic>(
        '/appointments/a1/cancel',
        method: 'PATCH',
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            statusCode: 200,
          ));

      await notifier.cancelAppointment('a1');

      expect(
        notifier.state.appointments.first.status,
        AppointmentStatus.cancelled,
      );
    });

    test('sets error on API failure', () async {
      when(mockApiClient.request<dynamic>(
        '/appointments/a1/cancel',
        method: 'PATCH',
      )).thenThrow(
        const ApiException(message: 'Error del servidor', statusCode: 500),
      );

      await notifier.cancelAppointment('a1');

      expect(notifier.state.error, 'Error del servidor');
    });
  });

  group('AppointmentsNotifier.completeAppointment', () {
    test('updates appointment status to completed', () async {
      final date = DateTime(2024, 6, 15);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-06-15'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: [_sampleJson(id: 'b1', status: 'confirmed')],
            statusCode: 200,
          ));
      await notifier.fetchForDate(date);

      when(mockApiClient.request<dynamic>(
        '/appointments/b1/complete',
        method: 'PATCH',
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            statusCode: 200,
          ));

      await notifier.completeAppointment('b1');

      expect(
        notifier.state.appointments.first.status,
        AppointmentStatus.completed,
      );
    });

    test('sets error on API failure', () async {
      when(mockApiClient.request<dynamic>(
        '/appointments/b1/complete',
        method: 'PATCH',
      )).thenThrow(
        const ApiException(message: 'No autorizado', statusCode: 403),
      );

      await notifier.completeAppointment('b1');

      expect(notifier.state.error, 'No autorizado');
    });
  });

  group('AppointmentsNotifier.mergeWebSocketEvent', () {
    test('adds new appointment for matching date', () async {
      final date = DateTime(2024, 6, 15);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-06-15'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: [_sampleJson(id: 'x1', startTime: '10:00')],
            statusCode: 200,
          ));
      await notifier.fetchForDate(date);

      notifier.mergeWebSocketEvent(
        'new_appointment',
        _sampleJson(id: 'x2', startTime: '09:00', date: '2024-06-15'),
      );

      expect(notifier.state.appointments, hasLength(2));
      // Sorted: 09:00 first.
      expect(notifier.state.appointments[0].id, 'x2');
      expect(notifier.state.appointments[1].id, 'x1');
    });

    test('ignores new appointment for different date', () async {
      final date = DateTime(2024, 6, 15);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-06-15'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: <dynamic>[],
            statusCode: 200,
          ));
      await notifier.fetchForDate(date);

      notifier.mergeWebSocketEvent(
        'new_appointment',
        _sampleJson(id: 'z1', date: '2024-06-16'),
      );

      expect(notifier.state.appointments, isEmpty);
    });

    test('updates status on cancelled event', () async {
      final date = DateTime(2024, 6, 15);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-06-15'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: [_sampleJson(id: 'c1', status: 'pending')],
            statusCode: 200,
          ));
      await notifier.fetchForDate(date);

      notifier.mergeWebSocketEvent('cancelled', {'id': 'c1'});

      expect(
        notifier.state.appointments.first.status,
        AppointmentStatus.cancelled,
      );
    });

    test('updates status on completed event', () async {
      final date = DateTime(2024, 6, 15);
      when(mockApiClient.request<dynamic>(
        '/appointments',
        queryParameters: {'date': '2024-06-15'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: [_sampleJson(id: 'd1', status: 'confirmed')],
            statusCode: 200,
          ));
      await notifier.fetchForDate(date);

      notifier.mergeWebSocketEvent('completed', {'id': 'd1'});

      expect(
        notifier.state.appointments.first.status,
        AppointmentStatus.completed,
      );
    });
  });
}
