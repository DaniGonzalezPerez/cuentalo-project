import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/constants.dart';
import 'package:cuadralo/providers/services_provider.dart';

@GenerateMocks([ApiClient])
import 'services_provider_test.mocks.dart';

void main() {
  late MockApiClient mockApiClient;
  late ServicesNotifier notifier;

  setUp(() {
    mockApiClient = MockApiClient();
    notifier = ServicesNotifier(apiClient: mockApiClient);
  });

  group('ServicesNotifier.fetchServices', () {
    test('loads services from API into state', () async {
      when(mockApiClient.request(ApiPaths.services)).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [
            {
              'id': 's1',
              'name': 'Corte',
              'duration_minutes': 30,
              'price': 15.0,
              'is_active': true,
              'created_at': '2025-01-01T00:00:00Z',
            },
            {
              'id': 's2',
              'name': 'Tinte',
              'duration_minutes': 60,
              'price': null,
              'is_active': true,
              'created_at': '2025-01-02T00:00:00Z',
            },
          ],
          statusCode: 200,
        ),
      );

      await notifier.fetchServices();

      expect(notifier.state.services, hasLength(2));
      expect(notifier.state.services[0].name, 'Corte');
      expect(notifier.state.services[1].durationMinutes, 60);
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, isNull);
    });

    test('sets error on API failure', () async {
      when(mockApiClient.request(ApiPaths.services))
          .thenThrow(const ApiException(message: 'Error de red'));

      await notifier.fetchServices();

      expect(notifier.state.services, isEmpty);
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, 'Error de red');
    });
  });

  group('ServicesNotifier.createService', () {
    test('adds created service to list', () async {
      when(mockApiClient.request(
        ApiPaths.services,
        method: 'POST',
        data: {'name': 'Manicura', 'duration_minutes': 45, 'price': 25.0},
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: {
            'id': 's3',
            'name': 'Manicura',
            'duration_minutes': 45,
            'price': 25.0,
            'is_active': true,
            'created_at': '2025-01-03T00:00:00Z',
          },
          statusCode: 201,
        ),
      );

      await notifier.createService(
        name: 'Manicura',
        durationMinutes: 45,
        price: 25.0,
      );

      expect(notifier.state.services, hasLength(1));
      expect(notifier.state.services[0].id, 's3');
      expect(notifier.state.services[0].name, 'Manicura');
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, isNull);
    });

    test('sets error on create failure', () async {
      when(mockApiClient.request(
        ApiPaths.services,
        method: 'POST',
        data: {'name': 'Fail', 'duration_minutes': 10},
      )).thenThrow(const ApiException(message: 'Nombre duplicado'));

      await notifier.createService(name: 'Fail', durationMinutes: 10);

      expect(notifier.state.services, isEmpty);
      expect(notifier.state.error, 'Nombre duplicado');
    });
  });

  group('ServicesNotifier.updateService', () {
    test('modifies the matching service in list', () async {
      // Seed initial state with a service.
      when(mockApiClient.request(ApiPaths.services)).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [
            {
              'id': 's1',
              'name': 'Corte',
              'duration_minutes': 30,
              'price': 15.0,
              'is_active': true,
              'created_at': '2025-01-01T00:00:00Z',
            },
          ],
          statusCode: 200,
        ),
      );
      await notifier.fetchServices();

      when(mockApiClient.request(
        '${ApiPaths.services}/s1',
        method: 'PATCH',
        data: {'name': 'Corte Premium', 'duration_minutes': 45},
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: {
            'id': 's1',
            'name': 'Corte Premium',
            'duration_minutes': 45,
            'price': 15.0,
            'is_active': true,
            'created_at': '2025-01-01T00:00:00Z',
          },
          statusCode: 200,
        ),
      );

      await notifier.updateService(
        id: 's1',
        name: 'Corte Premium',
        durationMinutes: 45,
      );

      expect(notifier.state.services, hasLength(1));
      expect(notifier.state.services[0].name, 'Corte Premium');
      expect(notifier.state.services[0].durationMinutes, 45);
      expect(notifier.state.isLoading, isFalse);
    });

    test('sets error on update failure', () async {
      when(mockApiClient.request(
        '${ApiPaths.services}/bad',
        method: 'PATCH',
        data: {'name': 'X'},
      )).thenThrow(const ApiException(message: 'No encontrado', statusCode: 404));

      await notifier.updateService(id: 'bad', name: 'X');

      expect(notifier.state.error, 'No encontrado');
    });
  });

  group('ServicesNotifier.deleteService', () {
    test('removes service from list', () async {
      // Seed two services.
      when(mockApiClient.request(ApiPaths.services)).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [
            {
              'id': 's1',
              'name': 'Corte',
              'duration_minutes': 30,
              'price': 15.0,
              'is_active': true,
              'created_at': '2025-01-01T00:00:00Z',
            },
            {
              'id': 's2',
              'name': 'Tinte',
              'duration_minutes': 60,
              'price': 40.0,
              'is_active': true,
              'created_at': '2025-01-02T00:00:00Z',
            },
          ],
          statusCode: 200,
        ),
      );
      await notifier.fetchServices();
      expect(notifier.state.services, hasLength(2));

      when(mockApiClient.request(
        '${ApiPaths.services}/s1',
        method: 'DELETE',
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          statusCode: 204,
        ),
      );

      await notifier.deleteService('s1');

      expect(notifier.state.services, hasLength(1));
      expect(notifier.state.services[0].id, 's2');
      expect(notifier.state.isLoading, isFalse);
    });

    test('sets error on delete failure', () async {
      when(mockApiClient.request(
        '${ApiPaths.services}/bad',
        method: 'DELETE',
      )).thenThrow(const ApiException(message: 'Error al eliminar'));

      await notifier.deleteService('bad');

      expect(notifier.state.error, 'Error al eliminar');
    });
  });
}
