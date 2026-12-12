import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import 'auth_provider.dart';
import 'constants.dart';
import '../providers/appointments_provider.dart';

/// Factory abstraction so tests can inject a fake [WebSocketChannel].
typedef WebSocketChannelFactory = WebSocketChannel Function(Uri uri);

/// Manages a single WebSocket connection with auto-reconnect and ping
/// keep-alive. Incoming events are forwarded to [AppointmentsNotifier].
class WsNotifier extends StateNotifier<WsConnectionState> {
  final Ref _ref;
  final WebSocketChannelFactory _channelFactory;

  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  Timer? _pingTimer;
  Timer? _reconnectTimer;
  int _reconnectAttempt = 0;
  String? _businessId;

  static const Duration _pingInterval = Duration(seconds: 30);
  static const Duration _maxReconnectDelay = Duration(seconds: 30);

  WsNotifier(this._ref, {WebSocketChannelFactory? channelFactory})
      : _channelFactory =
            channelFactory ?? ((uri) => WebSocketChannel.connect(uri)),
        super(WsConnectionState.disconnected);

  /// Open the WebSocket connection for [businessId].
  void connect(String businessId) {
    _businessId = businessId;
    _reconnectAttempt = 0;
    _openConnection();
  }

  /// Gracefully close the connection and cancel timers.
  void disconnect() {
    _cancelTimers();
    _subscription?.cancel();
    _subscription = null;
    _channel?.sink.close();
    _channel = null;
    _businessId = null;
    state = WsConnectionState.disconnected;
  }

  void _openConnection() {
    if (_businessId == null) return;

    state = WsConnectionState.connecting;

    final wsUrl = AppConstants.apiBaseUrl
        .replaceFirst(RegExp(r'^http'), 'ws')
        .replaceFirst(RegExp(r'/api/v1$'), '');
    final uri = Uri.parse('$wsUrl/ws/business/$_businessId');

    try {
      _channel = _channelFactory(uri);
    } catch (_) {
      _scheduleReconnect();
      return;
    }

    _subscription = _channel!.stream.listen(
      _onMessage,
      onError: (_) => _scheduleReconnect(),
      onDone: _scheduleReconnect,
    );

    state = WsConnectionState.connected;
    _authenticate(_channel!);
    _startPing();
  }

  /// The server closes the socket unless the first message carries the token.
  Future<void> _authenticate(WebSocketChannel channel) async {
    try {
      final token = await _ref
          .read(apiClientProvider)
          .storage
          .read(key: AppConstants.tokenKey);
      channel.sink.add(jsonEncode({'type': 'auth', 'token': token}));
    } catch (_) {
      // Connection may have dropped; reconnect will handle it.
    }
  }

  void _onMessage(dynamic raw) {
    // Any message means the server accepted us. Resetting here, not on
    // connect, keeps the backoff growing while the token is rejected.
    _reconnectAttempt = 0;
    try {
      final json = jsonDecode(raw as String) as Map<String, dynamic>;
      final event = json['event'] as String?;
      final data = json['data'] as Map<String, dynamic>?;
      if (event != null && data != null) {
        _ref
            .read(appointmentsProvider.notifier)
            .mergeWebSocketEvent(event, data);
      }
    } catch (_) {
      // Silently ignore malformed messages.
    }
  }

  void _startPing() {
    _pingTimer?.cancel();
    _pingTimer = Timer.periodic(_pingInterval, (_) {
      try {
        _channel?.sink.add(jsonEncode({'event': 'ping'}));
      } catch (_) {
        // Connection may have dropped; reconnect will handle it.
      }
    });
  }

  void _scheduleReconnect() {
    _cancelTimers();
    _subscription?.cancel();
    _subscription = null;
    _channel = null;
    state = WsConnectionState.disconnected;

    if (_businessId == null) return;

    final delay = Duration(
      seconds: min(
        pow(2, _reconnectAttempt).toInt(),
        _maxReconnectDelay.inSeconds,
      ),
    );
    _reconnectAttempt++;

    _reconnectTimer = Timer(delay, _openConnection);
  }

  void _cancelTimers() {
    _pingTimer?.cancel();
    _pingTimer = null;
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
  }

  @override
  void dispose() {
    disconnect();
    super.dispose();
  }
}

/// Simple connection state indicator.
enum WsConnectionState {
  disconnected,
  connecting,
  connected,
}

// ---------------------------------------------------------------------------
// Riverpod provider
// ---------------------------------------------------------------------------

final wsProvider =
    StateNotifierProvider<WsNotifier, WsConnectionState>((ref) {
  return WsNotifier(ref);
});
