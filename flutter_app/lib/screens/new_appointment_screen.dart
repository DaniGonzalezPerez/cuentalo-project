import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../core/api_client.dart';
import '../core/auth_provider.dart';
import '../core/constants.dart';
import '../models/available_slot.dart';
import '../models/client.dart';
import '../models/service.dart';
import '../providers/clients_provider.dart';
import '../providers/services_provider.dart';

/// Screen for manually creating a new appointment.
/// Follows a stepped flow: Client -> Service -> Date -> Time -> Confirm.
class NewAppointmentScreen extends ConsumerStatefulWidget {
  const NewAppointmentScreen({super.key});

  @override
  ConsumerState<NewAppointmentScreen> createState() =>
      _NewAppointmentScreenState();
}

class _NewAppointmentScreenState extends ConsumerState<NewAppointmentScreen> {
  // -- Form state --
  Client? _selectedClient;
  bool _isNewClient = false;
  final _newClientNameController = TextEditingController();
  final _newClientPhoneController = TextEditingController();
  final _clientSearchController = TextEditingController();
  Timer? _searchDebounce;

  Service? _selectedService;
  DateTime? _selectedDate;
  AvailableSlot? _selectedSlot;

  // -- Availability state --
  List<AvailableSlot> _availableSlots = [];
  bool _isFetchingSlots = false;
  String? _slotsError;

  // -- Submission --
  bool _isSubmitting = false;

  static final _dateFormat = DateFormat('yyyy-MM-dd');
  static final _displayDateFormat = DateFormat("EEEE d 'de' MMMM yyyy", 'es');

  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      ref.read(servicesNotifierProvider.notifier).fetchServices();
    });
  }

  @override
  void dispose() {
    _newClientNameController.dispose();
    _newClientPhoneController.dispose();
    _clientSearchController.dispose();
    _searchDebounce?.cancel();
    super.dispose();
  }

  // -- Client search --

  void _onSearchChanged(String query) {
    _searchDebounce?.cancel();
    _searchDebounce = Timer(const Duration(milliseconds: 400), () {
      ref.read(clientsNotifierProvider.notifier).searchClients(query);
    });
  }

  void _selectClient(Client client) {
    setState(() {
      _selectedClient = client;
      _isNewClient = false;
      _clientSearchController.text = client.name;
    });
    ref.read(clientsNotifierProvider.notifier).clear();
  }

  void _toggleNewClient() {
    setState(() {
      _isNewClient = !_isNewClient;
      if (_isNewClient) {
        _selectedClient = null;
        _clientSearchController.clear();
        ref.read(clientsNotifierProvider.notifier).clear();
      }
    });
  }

  // -- Service selection --

  void _selectService(Service? service) {
    setState(() {
      _selectedService = service;
      // Reset time slot when service changes.
      _selectedSlot = null;
      _availableSlots = [];
    });
    _fetchSlotsIfReady();
  }

  // -- Date selection --

  Future<void> _pickDate() async {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final picked = await showDatePicker(
      context: context,
      initialDate: _selectedDate ?? today,
      firstDate: today,
      lastDate: today.add(const Duration(days: 30)),
      locale: const Locale('es'),
      helpText: 'Seleccionar fecha',
    );
    if (picked != null) {
      setState(() {
        _selectedDate = picked;
        _selectedSlot = null;
        _availableSlots = [];
      });
      _fetchSlotsIfReady();
    }
  }

  // -- Availability fetching --

  Future<void> _fetchSlotsIfReady() async {
    if (_selectedDate == null || _selectedService == null) return;

    final authNotifier = ref.read(authNotifierProvider.notifier);
    final businessId = authNotifier.businessId;
    if (businessId == null) {
      setState(() {
        _slotsError = 'No se pudo obtener el negocio';
      });
      return;
    }

    setState(() {
      _isFetchingSlots = true;
      _slotsError = null;
      _availableSlots = [];
      _selectedSlot = null;
    });

    try {
      final apiClient = ref.read(apiClientProvider);
      final response = await apiClient.request<dynamic>(
        ApiPaths.availability(businessId),
        queryParameters: {
          'date': _dateFormat.format(_selectedDate!),
          'service_id': _selectedService!.id,
        },
      );

      final data = response.data as Map<String, dynamic>;
      final slotsJson = data['slots'] as List<dynamic>? ?? [];
      final slots = slotsJson
          .map((e) => AvailableSlot.fromJson(e as Map<String, dynamic>))
          .toList();

      if (mounted) {
        setState(() {
          _availableSlots = slots;
          _isFetchingSlots = false;
        });
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _isFetchingSlots = false;
          _slotsError = e.message;
        });
      }
    }
  }

  void _selectSlot(AvailableSlot slot) {
    setState(() {
      _selectedSlot = slot;
    });
  }

  // -- Validation --

  bool get _isClientReady {
    if (_isNewClient) {
      return _newClientNameController.text.trim().isNotEmpty;
    }
    return _selectedClient != null;
  }

  bool get _isFormComplete =>
      _isClientReady &&
      _selectedService != null &&
      _selectedDate != null &&
      _selectedSlot != null;

  // -- Submission --

  Future<void> _submit() async {
    if (!_isFormComplete || _isSubmitting) return;

    setState(() => _isSubmitting = true);

    try {
      final apiClient = ref.read(apiClientProvider);
      final authNotifier = ref.read(authNotifierProvider.notifier);
      final businessId = authNotifier.businessId ?? '';
      final body = <String, dynamic>{
        'service_id': _selectedService!.id,
        'date': _dateFormat.format(_selectedDate!),
        'start_time': _selectedSlot!.startTime,
      };

      if (_isNewClient) {
        body['client_name'] = _newClientNameController.text.trim();
        final phone = _newClientPhoneController.text.trim();
        if (phone.isNotEmpty) {
          body['client_phone'] = phone;
        }
      } else {
        body['client_id'] = _selectedClient!.id;
      }

      await apiClient.request(
        ApiPaths.appointments(businessId),
        method: 'POST',
        data: body,
      );

      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Cita creada')),
        );
        context.pop();
      }
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.message)),
        );
      }
    } finally {
      if (mounted) {
        setState(() => _isSubmitting = false);
      }
    }
  }

  // -- Build --

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Nueva cita'),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _buildClientSection(),
            const SizedBox(height: 24),
            _buildServiceSection(),
            const SizedBox(height: 24),
            _buildDateSection(),
            const SizedBox(height: 24),
            _buildTimeSection(),
            const SizedBox(height: 32),
            _buildConfirmSection(),
          ],
        ),
      ),
    );
  }

  // ---------------------------------------------------------------------------
  // 1. Client section
  // ---------------------------------------------------------------------------

  Widget _buildClientSection() {
    final clientsState = ref.watch(clientsNotifierProvider);

    return _SectionCard(
      title: 'Cliente',
      icon: Icons.person_outline,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (!_isNewClient) ...[
            TextField(
              controller: _clientSearchController,
              decoration: InputDecoration(
                labelText: 'Buscar por nombre o telefono',
                prefixIcon: const Icon(Icons.search),
                suffixIcon: _selectedClient != null
                    ? IconButton(
                        icon: const Icon(Icons.clear),
                        onPressed: () {
                          setState(() {
                            _selectedClient = null;
                            _clientSearchController.clear();
                          });
                          ref.read(clientsNotifierProvider.notifier).clear();
                        },
                      )
                    : null,
              ),
              onChanged: _onSearchChanged,
            ),
            if (clientsState.isLoading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 8),
                child: LinearProgressIndicator(),
              ),
            if (clientsState.clients.isNotEmpty && _selectedClient == null)
              Container(
                constraints: const BoxConstraints(maxHeight: 200),
                margin: const EdgeInsets.only(top: 4),
                decoration: BoxDecoration(
                  border: Border.all(color: Colors.grey[300]!),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: ListView.builder(
                  shrinkWrap: true,
                  itemCount: clientsState.clients.length,
                  itemBuilder: (context, index) {
                    final client = clientsState.clients[index];
                    return ListTile(
                      dense: true,
                      title: Text(client.name),
                      subtitle: client.phone != null
                          ? Text(client.phone!)
                          : null,
                      onTap: () => _selectClient(client),
                    );
                  },
                ),
              ),
            if (clientsState.clients.isEmpty &&
                !clientsState.isLoading &&
                _clientSearchController.text.trim().isNotEmpty &&
                _selectedClient == null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  'No se encontraron clientes',
                  style: TextStyle(color: Colors.grey[600], fontSize: 14),
                ),
              ),
          ],
          if (_isNewClient) ...[
            TextField(
              controller: _newClientNameController,
              decoration: const InputDecoration(
                labelText: 'Nombre del cliente',
                prefixIcon: Icon(Icons.person),
              ),
              onChanged: (_) => setState(() {}),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _newClientPhoneController,
              keyboardType: TextInputType.phone,
              decoration: const InputDecoration(
                labelText: 'Telefono (opcional)',
                prefixIcon: Icon(Icons.phone),
              ),
            ),
          ],
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: _toggleNewClient,
              icon: Icon(_isNewClient ? Icons.search : Icons.person_add),
              label: Text(
                _isNewClient ? 'Buscar cliente existente' : 'Crear nuevo cliente',
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ---------------------------------------------------------------------------
  // 2. Service section
  // ---------------------------------------------------------------------------

  Widget _buildServiceSection() {
    final servicesState = ref.watch(servicesNotifierProvider);
    final activeServices =
        servicesState.services.where((s) => s.isActive).toList();

    return _SectionCard(
      title: 'Servicio',
      icon: Icons.content_cut,
      child: servicesState.isLoading && activeServices.isEmpty
          ? const Center(child: CircularProgressIndicator())
          : DropdownButtonFormField<Service>(
              value: _selectedService,
              decoration: const InputDecoration(
                labelText: 'Seleccionar servicio',
              ),
              items: activeServices.map((s) {
                final priceText = s.price != null
                    ? ' - \u20AC${s.price!.toStringAsFixed(2)}'
                    : '';
                return DropdownMenuItem(
                  value: s,
                  child: Text('${s.name} (${s.durationMinutes} min$priceText)'),
                );
              }).toList(),
              onChanged: _selectService,
            ),
    );
  }

  // ---------------------------------------------------------------------------
  // 3. Date section
  // ---------------------------------------------------------------------------

  Widget _buildDateSection() {
    return _SectionCard(
      title: 'Fecha',
      icon: Icons.calendar_today,
      child: InkWell(
        onTap: _pickDate,
        borderRadius: BorderRadius.circular(8),
        child: InputDecorator(
          decoration: const InputDecoration(
            labelText: 'Seleccionar fecha',
            suffixIcon: Icon(Icons.arrow_drop_down),
          ),
          child: Text(
            _selectedDate != null
                ? _capitalize(_displayDateFormat.format(_selectedDate!))
                : '',
            style: Theme.of(context).textTheme.bodyLarge,
          ),
        ),
      ),
    );
  }

  // ---------------------------------------------------------------------------
  // 4. Time section
  // ---------------------------------------------------------------------------

  Widget _buildTimeSection() {
    if (_selectedDate == null || _selectedService == null) {
      return _SectionCard(
        title: 'Hora',
        icon: Icons.access_time,
        child: Text(
          'Selecciona servicio y fecha primero',
          style: TextStyle(color: Colors.grey[500]),
        ),
      );
    }

    if (_isFetchingSlots) {
      return _SectionCard(
        title: 'Hora',
        icon: Icons.access_time,
        child: const Center(child: CircularProgressIndicator()),
      );
    }

    if (_slotsError != null) {
      return _SectionCard(
        title: 'Hora',
        icon: Icons.access_time,
        child: Column(
          children: [
            Text(_slotsError!, style: const TextStyle(color: AppColors.error)),
            const SizedBox(height: 8),
            TextButton(
              onPressed: _fetchSlotsIfReady,
              child: const Text('Reintentar'),
            ),
          ],
        ),
      );
    }

    if (_availableSlots.isEmpty) {
      return _SectionCard(
        title: 'Hora',
        icon: Icons.access_time,
        child: Text(
          'No hay horarios disponibles para esta fecha',
          style: TextStyle(color: Colors.grey[600]),
        ),
      );
    }

    return _SectionCard(
      title: 'Hora',
      icon: Icons.access_time,
      child: Wrap(
        spacing: 8,
        runSpacing: 8,
        children: _availableSlots.map((slot) {
          final isSelected = _selectedSlot == slot;
          return ChoiceChip(
            label: Text(slot.startTime),
            selected: isSelected,
            onSelected: (_) => _selectSlot(slot),
          );
        }).toList(),
      ),
    );
  }

  // ---------------------------------------------------------------------------
  // 5. Confirm section
  // ---------------------------------------------------------------------------

  Widget _buildConfirmSection() {
    if (!_isFormComplete) {
      return FilledButton(
        onPressed: null,
        child: const Text('Confirmar cita'),
      );
    }

    final clientName = _isNewClient
        ? _newClientNameController.text.trim()
        : _selectedClient!.name;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Resumen de la cita',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                ),
                const Divider(),
                _SummaryRow(label: 'Cliente', value: clientName),
                _SummaryRow(
                  label: 'Servicio',
                  value: _selectedService!.name,
                ),
                _SummaryRow(
                  label: 'Fecha',
                  value:
                      _capitalize(_displayDateFormat.format(_selectedDate!)),
                ),
                _SummaryRow(
                  label: 'Hora',
                  value:
                      '${_selectedSlot!.startTime} - ${_selectedSlot!.endTime}',
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        SizedBox(
          height: 48,
          child: FilledButton(
            onPressed: _isSubmitting ? null : _submit,
            child: _isSubmitting
                ? const SizedBox(
                    width: 24,
                    height: 24,
                    child: CircularProgressIndicator(
                      strokeWidth: 2,
                      color: Colors.white,
                    ),
                  )
                : const Text('Confirmar cita'),
          ),
        ),
      ],
    );
  }

  String _capitalize(String text) {
    if (text.isEmpty) return text;
    return text[0].toUpperCase() + text.substring(1);
  }
}

// ---------------------------------------------------------------------------
// Reusable widgets
// ---------------------------------------------------------------------------

class _SectionCard extends StatelessWidget {
  final String title;
  final IconData icon;
  final Widget child;

  const _SectionCard({
    required this.title,
    required this.icon,
    required this.child,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Icon(icon, size: 20, color: AppColors.primary),
                const SizedBox(width: 8),
                Text(
                  title,
                  style: Theme.of(context).textTheme.titleSmall?.copyWith(
                        fontWeight: FontWeight.bold,
                        color: AppColors.primary,
                      ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            child,
          ],
        ),
      ),
    );
  }
}

class _SummaryRow extends StatelessWidget {
  final String label;
  final String value;

  const _SummaryRow({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 80,
            child: Text(
              label,
              style: TextStyle(
                color: Colors.grey[600],
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
          Expanded(
            child: Text(
              value,
              style: const TextStyle(fontWeight: FontWeight.w500),
            ),
          ),
        ],
      ),
    );
  }
}
