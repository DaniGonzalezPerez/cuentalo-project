import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/constants.dart';
import 'package:cuadralo/providers/clients_provider.dart';

@GenerateMocks([ApiClient])
import 'clients_provider_test.mocks.dart';

void main() {
  late MockApiClient mockApiClient;
  late ClientsNotifier notifier;

  setUp(() {
    mockApiClient = MockApiClient();
    notifier = ClientsNotifier(apiClient: mockApiClient);
  });

  group('ClientsNotifier.searchClients', () {
    test('loads matching clients from API', () async {
      when(mockApiClient.request<dynamic>(
        ApiPaths.clients,
        queryParameters: {'search': 'Maria'},
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [
            {
              'id': 'c1',
              'name': 'Maria Lopez',
              'phone': '+34600111222',
              'telegram_id': null,
              'created_at': '2025-01-01T00:00:00Z',
            },
          ],
          statusCode: 200,
        ),
      );

      await notifier.searchClients('Maria');

      expect(notifier.state.clients, hasLength(1));
      expect(notifier.state.clients[0].name, 'Maria Lopez');
      expect(notifier.state.clients[0].phone, '+34600111222');
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, isNull);
    });

    test('handles paginated response with items key', () async {
      when(mockApiClient.request<dynamic>(
        ApiPaths.clients,
        queryParameters: {'search': 'Ana'},
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: {
            'items': [
              {
                'id': 'c2',
                'name': 'Ana Garcia',
                'phone': null,
                'telegram_id': 'ana_tg',
                'created_at': '2025-02-01T00:00:00Z',
              },
            ],
            'total': 1,
          },
          statusCode: 200,
        ),
      );

      await notifier.searchClients('Ana');

      expect(notifier.state.clients, hasLength(1));
      expect(notifier.state.clients[0].name, 'Ana Garcia');
      expect(notifier.state.clients[0].telegramId, 'ana_tg');
    });

    test('returns empty list when no matches', () async {
      when(mockApiClient.request<dynamic>(
        ApiPaths.clients,
        queryParameters: {'search': 'ZZZ'},
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [],
          statusCode: 200,
        ),
      );

      await notifier.searchClients('ZZZ');

      expect(notifier.state.clients, isEmpty);
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, isNull);
    });

    test('clears state when query is empty', () async {
      // First do a search so state has results.
      when(mockApiClient.request<dynamic>(
        ApiPaths.clients,
        queryParameters: {'search': 'X'},
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [
            {
              'id': 'c1',
              'name': 'X User',
              'created_at': '',
            },
          ],
          statusCode: 200,
        ),
      );
      await notifier.searchClients('X');
      expect(notifier.state.clients, hasLength(1));

      // Now search with empty query.
      await notifier.searchClients('');

      expect(notifier.state.clients, isEmpty);
      expect(notifier.state.isLoading, isFalse);
    });

    test('sets error on API failure', () async {
      when(mockApiClient.request<dynamic>(
        ApiPaths.clients,
        queryParameters: {'search': 'fail'},
      )).thenThrow(const ApiException(message: 'Error de red'));

      await notifier.searchClients('fail');

      expect(notifier.state.clients, isEmpty);
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, 'Error de red');
    });
  });

  group('ClientsNotifier.clear', () {
    test('resets state to initial', () async {
      when(mockApiClient.request<dynamic>(
        ApiPaths.clients,
        queryParameters: {'search': 'X'},
      )).thenAnswer(
        (_) async => Response(
          requestOptions: RequestOptions(),
          data: [
            {
              'id': 'c1',
              'name': 'X User',
              'created_at': '',
            },
          ],
          statusCode: 200,
        ),
      );
      await notifier.searchClients('X');
      expect(notifier.state.clients, isNotEmpty);

      notifier.clear();

      expect(notifier.state.clients, isEmpty);
      expect(notifier.state.isLoading, isFalse);
      expect(notifier.state.error, isNull);
    });
  });
}
