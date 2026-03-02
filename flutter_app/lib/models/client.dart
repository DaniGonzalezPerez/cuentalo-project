/// Domain model for a business client.
class Client {
  final String id;
  final String name;
  final String? phone;
  final String? telegramId;
  final String createdAt;

  const Client({
    required this.id,
    required this.name,
    this.phone,
    this.telegramId,
    required this.createdAt,
  });

  factory Client.fromJson(Map<String, dynamic> json) {
    return Client(
      id: json['id'] as String,
      name: json['name'] as String,
      phone: json['phone'] as String?,
      telegramId: json['telegram_id'] as String?,
      createdAt: json['created_at'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'name': name,
      'phone': phone,
      'telegram_id': telegramId,
      'created_at': createdAt,
    };
  }

  Client copyWith({
    String? id,
    String? name,
    String? phone,
    String? telegramId,
    String? createdAt,
  }) {
    return Client(
      id: id ?? this.id,
      name: name ?? this.name,
      phone: phone ?? this.phone,
      telegramId: telegramId ?? this.telegramId,
      createdAt: createdAt ?? this.createdAt,
    );
  }

  @override
  bool operator ==(Object other) =>
      identical(this, other) || other is Client && other.id == id;

  @override
  int get hashCode => id.hashCode;
}
