import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/constants.dart';
import 'package:cuadralo/models/schedule.dart';
import 'package:cuadralo/providers/schedules_provider.dart';

@GenerateMocks([ApiClient])
import 'schedules_provider_test.mocks.dart';

void main() {
  late MockApiClient mockApiClient;
  late SchedulesNotifier notifier;

  setUp(() {
    mockApiClient = MockApiClient();
    notifier = SchedulesNotifier(apiClient: mockApiClient);
  });

  group('SchedulesNotifier.fetchSchedule', () {
    test('loads schedule slots from API', () async {
      when(mockApiClient.request(ApiPaths.schedules)).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [
            {
              'id': 'sch1',
              'day_of_week': 0,
              'start_time': '09:00',
              'end_time': '18:00',
              'is_active': true,
            },
            {
              'id': 'sch2',
              'day_of_week': 1,
              'start_time': '10:00',
              'end_time': '17:00',
              'is_active': true,
            },
          ],
          statusCode: 200,
        ),
      );

      await notifier.fetchSchedule();

      expect(notifier.state.slots, hasLength(2));
      expect(notifier.state.slots[0].dayOfWeek, 0);
      expect(notifier.state.slots[0].startTime, '09:00');
      expect(notifier.state.slots[1].dayOfWeek, 1);
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, isNull);
    });

    test('sets error on API failure', () async {
      when(mockApiClient.request(ApiPaths.schedules))
          .thenThrow(const ApiException(message: 'Sin conexion'));

      await notifier.fetchSchedule();

      expect(notifier.state.slots, isEmpty);
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, 'Sin conexion');
    });
  });

  group('SchedulesNotifier.saveSchedule', () {
    test('sends PUT request with slots', () async {
      final slots = [
        const ScheduleSlot(
          dayOfWeek: 0,
          startTime: '08:00',
          endTime: '16:00',
          isActive: true,
        ),
        const ScheduleSlot(
          dayOfWeek: 4,
          startTime: '10:00',
          endTime: '14:00',
          isActive: true,
        ),
      ];

      when(mockApiClient.request(
        ApiPaths.schedules,
        method: 'PUT',
        data: {
          'slots': slots.map((s) => s.toJson()).toList(),
        },
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          statusCode: 200,
        ),
      );

      await notifier.saveSchedule(slots);

      expect(notifier.state.slots, hasLength(2));
      expect(notifier.state.slots[0].startTime, '08:00');
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, isNull);

      verify(mockApiClient.request(
        ApiPaths.schedules,
        method: 'PUT',
        data: anyNamed('data'),
      )).called(1);
    });

    test('sets error on save failure', () async {
      when(mockApiClient.request(
        ApiPaths.schedules,
        method: 'PUT',
        data: anyNamed('data'),
      )).thenThrow(const ApiException(message: 'Error al guardar'));

      await notifier.saveSchedule([]);

      expect(notifier.state.error, 'Error al guardar');
      expect(notifier.state.isLoading, isFalse);
    });
  });

  group('SchedulesNotifier.updateSlotLocally', () {
    test('updates existing slot for a day', () async {
      // Seed with initial data.
      when(mockApiClient.request(ApiPaths.schedules)).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [
            {
              'day_of_week': 0,
              'start_time': '09:00',
              'end_time': '18:00',
              'is_active': true,
            },
          ],
          statusCode: 200,
        ),
      );
      await notifier.fetchSchedule();

      notifier.updateSlotLocally(
        0,
        const ScheduleSlot(
          dayOfWeek: 0,
          startTime: '10:00',
          endTime: '17:00',
          isActive: true,
        ),
      );

      expect(notifier.state.slots, hasLength(1));
      expect(notifier.state.slots[0].startTime, '10:00');
      expect(notifier.state.slots[0].endTime, '17:00');
    });

    test('adds new slot when day not present', () async {
      // Start with empty schedule.
      when(mockApiClient.request(ApiPaths.schedules)).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: <dynamic>[],
          statusCode: 200,
        ),
      );
      await notifier.fetchSchedule();
      expect(notifier.state.slots, isEmpty);

      notifier.updateSlotLocally(
        3,
        const ScheduleSlot(
          dayOfWeek: 3,
          startTime: '08:00',
          endTime: '15:00',
          isActive: true,
        ),
      );

      expect(notifier.state.slots, hasLength(1));
      expect(notifier.state.slots[0].dayOfWeek, 3);
    });
  });
}
