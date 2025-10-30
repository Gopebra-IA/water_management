# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import date

class WaterMeter(models.Model):
    _name = 'water.meter'
    _description = 'Contador de Agua'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'installation_date desc, serial_number'

    name = fields.Char(
        string='Nombre',
        compute='_compute_name',
        store=True
    )
    
    serial_number = fields.Char(
        string='Número de Serie',
        required=True,
        copy=False,
        index=True,
        tracking=True
    )
    
    property_id = fields.Many2one(
        'water.property',
        string='Propiedad',
        required=True,
        tracking=True
    )
    
    partner_id = fields.Many2one(
        'res.partner',
        string='Propietario',
        related='property_id.partner_id',
        store=True
    )
    
    # Características técnicas
    diameter = fields.Integer(
        string='Diámetro (mm)',
        default=20,
        tracking=True
    )
    
    brand = fields.Char(string='Marca')
    model = fields.Char(string='Modelo')
    
    meter_type = fields.Selection([
        ('single_jet', 'Chorro Único'),
        ('multi_jet', 'Chorro Múltiple'),
        ('volumetric', 'Volumétrico'),
        ('ultrasonic', 'Ultrasónico'),
        ('electromagnetic', 'Electromagnético')
    ], string='Tipo', default='multi_jet')
    
    # Fechas
    installation_date = fields.Date(
        string='Fecha Instalación',
        default=fields.Date.context_today,
        required=True,
        tracking=True
    )
    
    removal_date = fields.Date(
        string='Fecha Retirada',
        tracking=True
    )
    
    last_calibration_date = fields.Date(
        string='Última Calibración'
    )
    
    next_calibration_date = fields.Date(
        string='Próxima Calibración',
        compute='_compute_next_calibration_date',
        store=True
    )
    
    # Lecturas
    reading_ids = fields.One2many(
        'water.reading',
        'meter_id',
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
    
    initial_reading = fields.Float(
        string='Lectura Inicial (m³)',
        default=0.0,
        tracking=True
    )
    
    total_consumption = fields.Float(
        string='Consumo Total (m³)',
        compute='_compute_total_consumption',
        store=True
    )
    
    # Cambios de contador
    change_ids = fields.One2many(
        'water.meter.change',
        'old_meter_id',
        string='Cambios Realizados'
    )
    
    replaced_by_id = fields.Many2one(
        'water.meter',
        string='Reemplazado Por',
        tracking=True
    )
    
    replaces_id = fields.Many2one(
        'water.meter',
        string='Reemplaza a',
        tracking=True
    )
    
    # Estado
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('active', 'Activo'),
        ('maintenance', 'Mantenimiento'),
        ('broken', 'Averiado'),
        ('removed', 'Retirado')
    ], string='Estado', default='draft', required=True, tracking=True)
    
    # Alertas
    max_consumption_alert = fields.Float(
        string='Alerta Consumo Máximo (m³)',
        default=100.0,
        help='Genera alerta si el consumo supera este valor'
    )
    
    min_consumption_alert = fields.Float(
        string='Alerta Consumo Mínimo (m³)',
        default=0.0,
        help='Genera alerta si el consumo está por debajo de este valor'
    )
    
    # Ubicación
    location = fields.Text(
        string='Ubicación',
        help='Descripción de la ubicación del contador'
    )
    
    # Comentarios
    notes = fields.Text(string='Notas')
    
    # Campos técnicos
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company
    )

    _sql_constraints = [
        ('serial_number_unique', 'unique(serial_number)', 
         'El número de serie del contador debe ser único!')
    ]

    @api.depends('serial_number', 'property_id.name')
    def _compute_name(self):
        for meter in self:
            if meter.serial_number and meter.property_id:
                meter.name = f"{meter.serial_number} - {meter.property_id.name}"
            elif meter.serial_number:
                meter.name = meter.serial_number
            else:
                meter.name = _('Nuevo Contador')

    @api.depends('last_calibration_date')
    def _compute_next_calibration_date(self):
        for meter in self:
            if meter.last_calibration_date:
                # Calibración cada 5 años (puedes ajustar)
                from dateutil.relativedelta import relativedelta
                meter.next_calibration_date = meter.last_calibration_date + relativedelta(years=5)
            else:
                meter.next_calibration_date = False

    @api.depends('reading_ids', 'reading_ids.reading_date')
    def _compute_last_reading(self):
        for meter in self:
            last_reading = meter.reading_ids.sorted('reading_date', reverse=True)
            meter.last_reading_id = last_reading[0] if last_reading else False

    @api.depends('last_reading_value', 'initial_reading')
    def _compute_total_consumption(self):
        for meter in self:
            meter.total_consumption = meter.last_reading_value - meter.initial_reading

    @api.constrains('installation_date', 'removal_date')
    def _check_dates(self):
        for meter in self:
            if meter.removal_date and meter.installation_date:
                if meter.removal_date < meter.installation_date:
                    raise ValidationError(
                        _('La fecha de retirada no puede ser anterior a la fecha de instalación.')
                    )

    def action_activate(self):
        """Activar contador"""
        for meter in self:
            # Desactivar otros contadores de la misma propiedad
            other_meters = self.env['water.meter'].search([
                ('property_id', '=', meter.property_id.id),
                ('id', '!=', meter.id),
                ('state', '=', 'active')
            ])
            other_meters.write({'state': 'removed'})
            
            meter.write({'state': 'active'})

    def action_set_maintenance(self):
        """Poner en mantenimiento"""
        self.write({'state': 'maintenance'})

    def action_set_broken(self):
        """Marcar como averiado"""
        self.write({'state': 'broken'})

    def action_remove(self):
        """Retirar contador"""
        self.write({
            'state': 'removed',
            'removal_date': fields.Date.context_today(self)
        })

    def action_replace_meter(self):
        """Iniciar proceso de cambio de contador"""
        self.ensure_one()
        return {
            'name': _('Cambiar Contador'),
            'type': 'ir.actions.act_window',
            'res_model': 'water.meter.change.wizard',
            'view_mode': 'form',
            'context': {
                'default_old_meter_id': self.id,
                'default_property_id': self.property_id.id,
            },
            'target': 'new'
        }

    def action_view_readings(self):
        """Ver lecturas del contador"""
        self.ensure_one()
        return {
            'name': _('Lecturas del Contador %s') % self.serial_number,
            'type': 'ir.actions.act_window',
            'res_model': 'water.reading',
            'view_mode': 'tree,form,graph',
            'domain': [('meter_id', '=', self.id)],
            'context': {'default_meter_id': self.id}
        }
