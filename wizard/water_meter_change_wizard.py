# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class WaterMeterChangeWizard(models.TransientModel):
    _name = 'water.meter.change.wizard'
    _description = 'Asistente de Cambio de Contador'

    property_id = fields.Many2one(
        'water.property',
        string='Propiedad',
        required=True
    )
    
    old_meter_id = fields.Many2one(
        'water.meter',
        string='Contador Actual',
        required=True
    )
    
    old_meter_reading = fields.Float(
        string='Lectura Final (m³)',
        required=True,
        digits=(12, 2),
        help='Última lectura del contador actual'
    )
    
    # Nuevo contador
    create_new_meter = fields.Boolean(
        string='Crear Nuevo Contador',
        default=True
    )
    
    new_meter_id = fields.Many2one(
        'water.meter',
        string='Contador Nuevo (Existente)',
        domain=[('state', '=', 'draft')]
    )
    
    new_meter_serial = fields.Char(
        string='Número de Serie',
        required=True
    )
    
    new_meter_diameter = fields.Integer(
        string='Diámetro (mm)',
        default=20
    )
    
    new_meter_brand = fields.Char(string='Marca')
    new_meter_model = fields.Char(string='Modelo')
    
    new_meter_type = fields.Selection([
        ('single_jet', 'Chorro Único'),
        ('multi_jet', 'Chorro Múltiple'),
        ('volumetric', 'Volumétrico'),
        ('ultrasonic', 'Ultrasónico'),
        ('electromagnetic', 'Electromagnético')
    ], string='Tipo', default='multi_jet')
    
    new_meter_initial_reading = fields.Float(
        string='Lectura Inicial (m³)',
        default=0.0,
        digits=(12, 2)
    )
    
    # Información del cambio
    change_date = fields.Date(
        string='Fecha de Cambio',
        required=True,
        default=fields.Date.context_today
    )
    
    reason = fields.Selection([
        ('broken', 'Avería'),
        ('maintenance', 'Mantenimiento'),
        ('calibration', 'Calibración'),
        ('upgrade', 'Actualización'),
        ('other', 'Otro')
    ], string='Motivo', required=True, default='broken')
    
    reason_description = fields.Text(
        string='Descripción del Motivo'
    )
    
    technician_id = fields.Many2one(
        'res.users',
        string='Técnico',
        default=lambda self: self.env.user
    )
    
    cost = fields.Monetary(
        string='Coste',
        currency_field='currency_id'
    )
    
    invoice_customer = fields.Boolean(
        string='Facturar al Cliente',
        default=False
    )
    
    notes = fields.Text(string='Notas')
    
    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id
    )

    @api.onchange('property_id')
    def _onchange_property_id(self):
        """Cargar contador activo de la propiedad"""
        if self.property_id and self.property_id.active_meter_id:
            self.old_meter_id = self.property_id.active_meter_id
            # Cargar última lectura
            last_reading = self.env['water.reading'].search([
                ('meter_id', '=', self.old_meter_id.id)
            ], order='reading_date desc', limit=1)
            if last_reading:
                self.old_meter_reading = last_reading.reading_value

    @api.onchange('create_new_meter')
    def _onchange_create_new_meter(self):
        """Limpiar campos según opción"""
        if self.create_new_meter:
            self.new_meter_id = False
        else:
            self.new_meter_serial = False
            self.new_meter_diameter = False
            self.new_meter_brand = False
            self.new_meter_model = False

    def action_change_meter(self):
        """Ejecutar cambio de contador"""
        self.ensure_one()
        
        # Validaciones
        if not self.create_new_meter and not self.new_meter_id:
            raise UserError(_('Debe seleccionar un contador existente o crear uno nuevo.'))
        
        # Crear o usar contador nuevo
        if self.create_new_meter:
            # Verificar que no exista el número de serie
            existing = self.env['water.meter'].search([
                ('serial_number', '=', self.new_meter_serial)
            ])
            if existing:
                raise UserError(_('Ya existe un contador con el número de serie %s') % self.new_meter_serial)
            
            new_meter = self.env['water.meter'].create({
                'serial_number': self.new_meter_serial,
                'property_id': self.property_id.id,
                'diameter': self.new_meter_diameter,
                'brand': self.new_meter_brand,
                'model': self.new_meter_model,
                'meter_type': self.new_meter_type,
                'installation_date': self.change_date,
                'initial_reading': self.new_meter_initial_reading,
                'state': 'draft',
            })
        else:
            new_meter = self.new_meter_id
            new_meter.write({
                'property_id': self.property_id.id,
                'installation_date': self.change_date,
                'initial_reading': self.new_meter_initial_reading,
            })
        
        # Crear registro de cambio
        change = self.env['water.meter.change'].create({
            'property_id': self.property_id.id,
            'old_meter_id': self.old_meter_id.id,
            'old_meter_reading': self.old_meter_reading,
            'new_meter_id': new_meter.id,
            'new_meter_initial_reading': self.new_meter_initial_reading,
            'change_date': self.change_date,
            'reason': self.reason,
            'reason_description': self.reason_description,
            'technician_id': self.technician_id.id,
            'cost': self.cost,
            'invoice_customer': self.invoice_customer,
            'notes': self.notes,
            'state': 'in_progress'
        })
        
        # Completar el cambio
        change.action_complete()
        
        return {
            'type': 'ir.actions.act_window',
            'name': _('Cambio de Contador'),
            'res_model': 'water.meter.change',
            'res_id': change.id,
            'view_mode': 'form',
            'target': 'current',
        }
