/// Domain model for a business service (e.g. "Corte de pelo", "Manicura").
class Service {
  final String id;
  final String name;
  final int durationMinutes;
  final double? price;
  final bool isActive;
  final String createdAt;

  const Service({
    required this.id,
    required this.name,
    required this.durationMinutes,
    this.price,
    this.isActive = true,
    required this.createdAt,
  });

  factory Service.fromJson(Map<String, dynamic> json) {
    return Service(
      id: json['id'] as String,
      name: json['name'] as String,
      durationMinutes: json['duration_minutes'] as int,
      price: (json['price'] as num?)?.toDouble(),
      isActive: json['is_active'] as bool? ?? true,
      createdAt: json['created_at'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'name': name,
      'duration_minutes': durationMinutes,
      'price': price,
      'is_active': isActive,
      'created_at': createdAt,
    };
  }

  Service copyWith({
    String? id,
    String? name,
    int? durationMinutes,
    double? price,
    bool? isActive,
    String? createdAt,
  }) {
    return Service(
      id: id ?? this.id,
      name: name ?? this.name,
      durationMinutes: durationMinutes ?? this.durationMinutes,
      price: price ?? this.price,
      isActive: isActive ?? this.isActive,
      createdAt: createdAt ?? this.createdAt,
    );
  }

  @override
  bool operator ==(Object other) =>
      identical(this, other) || other is Service && other.id == id;

  @override
  int get hashCode => id.hashCode;
}
