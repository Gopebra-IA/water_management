# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class WaterProperty(models.Model):
    _name = 'water.property'
    _description = 'Propiedad con Suministro de Agua'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'code, name'

    name = fields.Char(
        string='Nombre',
        required=True,
        tracking=True
    )
    
    code = fields.Char(
        string='Código',
        required=True,
        copy=False,
        index=True,
        tracking=True
    )
    
    partner_id = fields.Many2one(
        'res.partner',
        string='Propietario',
        required=True,
        tracking=True,
        domain=[('is_water_customer', '=', True)]
    )
    
    # Dirección
    street = fields.Char(string='Calle')
    street_number = fields.Char(string='Número')
    staircase = fields.Char(string='Escalera')
    floor = fields.Char(string='Piso')
    door = fields.Char(string='Puerta')
    zip = fields.Char(string='C.P.')
    city = fields.Char(string='Ciudad')
    state_id = fields.Many2one('res.country.state', string='Provincia')
    country_id = fields.Many2one('res.country', string='País')
    
    full_address = fields.Char(
        string='Dirección Completa',
        compute='_compute_full_address',
        store=True
    )
    
    # Información del contador
    meter_ids = fields.One2many(
        'water.meter',
        'property_id',
        string='Contadores'
    )
    
    active_meter_id = fields.Many2one(
        'water.meter',
        string='Contador Activo',
        compute='_compute_active_meter',
        store=True
    )
    
    meter_count = fields.Integer(
        string='Nº Contadores',
        compute='_compute_meter_count'
    )
    
    # Lecturas
    reading_ids = fields.One2many(
        'water.reading',
        'property_id',
        string='Lecturas'
    )
    
    last_reading_id = fields.Many2one(
        'water.reading',
        string='Última Lectura',
        compute='_compute_last_reading',
        store=True
    )
    
    last_reading_value = fields.Float(
        string='Última Lectura (m³)',
        related='last_reading_id.reading_value',
        store=True
    )
    
    last_reading_date = fields.Date(
        string='Fecha Última Lectura',
        related='last_reading_id.reading_date',
        store=True
    )
    
    # Facturación
    invoice_ids = fields.One2many(
        'water.invoice',
        'property_id',
        string='Facturas'
    )
    
    to_invoice = fields.Boolean(
        string='Facturar',
        default=True,
        tracking=True
    )
    
    electronic_invoice = fields.Boolean(
        string='Factura Electrónica',
        default=False
    )
    
    # Información adicional
    parcel = fields.Char(string='Parcela')
    zone = fields.Char(string='Zona')
    places = fields.Integer(string='Plazas', default=0)
    
    phone = fields.Char(string='Teléfono')
    email = fields.Char(string='Email')
    
    municipality_id = fields.Many2one(
        'res.city',
        string='Municipio'
    )
    
    # Geolocalización
    geolocation = fields.Char(string='Geolocalización')
    partner_latitude = fields.Float(string='Latitud', digits=(10, 7))
    partner_longitude = fields.Float(string='Longitud', digits=(10, 7))
    
    # Ruta y orden
    route_id = fields.Many2one(
        'water.route',
        string='Ruta'
    )
    
    print_order = fields.Integer(
        string='Orden Impresión',
        default=0
    )
    
    # Estado
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('active', 'Activo'),
        ('suspended', 'Suspendido'),
        ('cancelled', 'Cancelado')
    ], string='Estado', default='draft', tracking=True)
    
    # Comentarios
    comments = fields.Text(string='Comentarios')
    reader_comments = fields.Text(string='Comentarios del Lector')
    
    # Campos técnicos
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company
    )

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'El código de la propiedad debe ser único!')
    ]

    @api.depends('street', 'street_number', 'staircase', 'floor', 'door', 'zip', 'city')
    def _compute_full_address(self):
        for record in self:
            parts = []
            if record.street:
                parts.append(record.street)
            if record.street_number:
                parts.append(record.street_number)
            if record.staircase:
                parts.append(f"Esc. {record.staircase}")
            if record.floor:
                parts.append(f"{record.floor}º")
            if record.door:
                parts.append(record.door)
            if record.zip:
                parts.append(f"({record.zip})")
            if record.city:
                parts.append(record.city)
            record.full_address = ', '.join(parts)

    @api.depends('meter_ids', 'meter_ids.state')
    def _compute_active_meter(self):
        for record in self:
            active_meter = record.meter_ids.filtered(lambda m: m.state == 'active')
            record.active_meter_id = active_meter[0] if active_meter else False

    @api.depends('meter_ids')
    def _compute_meter_count(self):
        for record in self:
            record.meter_count = len(record.meter_ids)

    @api.depends('reading_ids', 'reading_ids.reading_date')
    def _compute_last_reading(self):
        for record in self:
            last_reading = record.reading_ids.sorted('reading_date', reverse=True)
            record.last_reading_id = last_reading[0] if last_reading else False

    def action_activate(self):
        """Activar propiedad"""
        self.write({'state': 'active'})

    def action_suspend(self):
        """Suspender propiedad"""
        self.write({'state': 'suspended'})

    def action_cancel(self):
        """Cancelar propiedad"""
        self.write({'state': 'cancelled'})

    def action_view_meters(self):
        """Ver contadores de la propiedad"""
        self.ensure_one()
        return {
            'name': _('Contadores de %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'water.meter',
            'view_mode': 'tree,form',
            'domain': [('property_id', '=', self.id)],
            'context': {'default_property_id': self.id}
        }

    def action_view_readings(self):
        """Ver lecturas de la propiedad"""
        self.ensure_one()
        return {
            'name': _('Lecturas de %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'water.reading',
            'view_mode': 'tree,form,graph',
            'domain': [('property_id', '=', self.id)],
            'context': {'default_property_id': self.id}
        }

    def action_new_reading(self):
        """Crear nueva lectura"""
        self.ensure_one()
        if not self.active_meter_id:
            raise ValidationError(_('La propiedad no tiene un contador activo.'))
        
        return {
            'name': _('Nueva Lectura'),
            'type': 'ir.actions.act_window',
            'res_model': 'water.reading',
            'view_mode': 'form',
            'context': {
                'default_property_id': self.id,
                'default_meter_id': self.active_meter_id.id,
                'default_partner_id': self.partner_id.id,
            },
            'target': 'new'
        }


class WaterRoute(models.Model):
    _name = 'water.route'
    _description = 'Ruta de Lectura'
    _order = 'name'

    name = fields.Char(
        string='Nombre',
        required=True
    )
    
    code = fields.Char(
        string='Código',
        required=True
    )
    
    property_ids = fields.One2many(
        'water.property',
        'route_id',
        string='Propiedades'
    )
    
    property_count = fields.Integer(
        string='Nº Propiedades',
        compute='_compute_property_count'
    )
    
    sector = fields.Integer(
        string='Sector',
        default=1
    )
    
    active = fields.Boolean(default=True)
    
    description = fields.Text(string='Descripción')

    @api.depends('property_ids')
    def _compute_property_count(self):
        for route in self:
            route.property_count = len(route.property_ids)
