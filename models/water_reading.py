# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from datetime import datetime, timedelta

class WaterReading(models.Model):
    _name = 'water.reading'
    _description = 'Lectura de Contador de Agua'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'reading_date desc, id desc'

    name = fields.Char(
        string='Referencia',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('Nuevo')
    )
    
    property_id = fields.Many2one(
        'water.property',
        string='Propiedad',
        required=True,
        tracking=True,
        states={'validated': [('readonly', True)], 'invoiced': [('readonly', True)]}
    )
    
    meter_id = fields.Many2one(
        'water.meter',
        string='Contador',
        required=True,
        tracking=True,
        states={'validated': [('readonly', True)], 'invoiced': [('readonly', True)]}
    )
    
    partner_id = fields.Many2one(
        'res.partner',
        string='Cliente',
        related='property_id.partner_id',
        store=True,
        readonly=True
    )
    
    # Fechas
    reading_date = fields.Date(
        string='Fecha Lectura',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
        states={'validated': [('readonly', True)], 'invoiced': [('readonly', True)]}
    )
    
    period_start_date = fields.Date(
        string='Fecha Inicio Período',
        compute='_compute_period_dates',
        store=True
    )
    
    period_end_date = fields.Date(
        string='Fecha Fin Período',
        compute='_compute_period_dates',
        store=True
    )
    
    days_in_period = fields.Integer(
        string='Días del Período',
        compute='_compute_days_in_period',
        store=True
    )
    
    # Lecturas
    reading_value = fields.Float(
        string='Lectura Actual (m³)',
        required=True,
        digits=(12, 2),
        tracking=True,
        states={'validated': [('readonly', True)], 'invoiced': [('readonly', True)]}
    )
    
    previous_reading_id = fields.Many2one(
        'water.reading',
        string='Lectura Anterior',
        compute='_compute_previous_reading',
        store=True
    )
    
    previous_reading_value = fields.Float(
        string='Lectura Anterior (m³)',
        related='previous_reading_id.reading_value',
        store=True
    )
    
    previous_reading_date = fields.Date(
        string='Fecha Lectura Anterior',
        related='previous_reading_id.reading_date',
        store=True
    )
    
    # Consumo
    consumption = fields.Float(
        string='Consumo (m³)',
        compute='_compute_consumption',
        store=True,
        tracking=True
    )
    
    average_consumption = fields.Float(
        string='Consumo Promedio (m³)',
        compute='_compute_average_consumption',
        store=True
    )
    
    consumption_to_invoice = fields.Float(
        string='Consumo a Facturar (m³)',
        compute='_compute_consumption_to_invoice',
        store=True
    )
    
    # Estado del contador
    meter_state = fields.Selection([
        ('normal', 'Normal'),
        ('stopped', 'Parado'),
        ('broken', 'Averiado'),
        ('replaced', 'Reemplazado')
    ], string='Estado Contador', default='normal', tracking=True)
    
    # Incidencias
    has_incident = fields.Boolean(
        string='Tiene Incidencia',
        default=False,
        tracking=True
    )
    
    incident_type = fields.Selection([
        ('leak', 'Posible Fuga'),
        ('high_consumption', 'Consumo Elevado'),
        ('low_consumption', 'Consumo Bajo'),
        ('meter_stopped', 'Contador Parado'),
        ('access_denied', 'Acceso Denegado'),
        ('other', 'Otra')
    ], string='Tipo Incidencia')
    
    incident_description = fields.Text(
        string='Descripción Incidencia'
    )
    
    # Ruta
    route_id = fields.Many2one(
        'water.route',
        string='Ruta',
        related='property_id.route_id',
        store=True
    )
    
    sector = fields.Integer(
        string='Sector',
        related='route_id.sector',
        store=True
    )
    
    visited = fields.Boolean(
        string='Visitado',
        default=False,
        tracking=True
    )
    
    # Período de facturación
    billing_period_id = fields.Many2one(
        'water.billing.period',
        string='Período Facturación'
    )
    
    # Facturación
    invoice_id = fields.Many2one(
        'water.invoice',
        string='Factura',
        readonly=True,
        copy=False
    )
    
    invoiced = fields.Boolean(
        string='Facturado',
        compute='_compute_invoiced',
        store=True
    )
    
    to_invoice = fields.Boolean(
        string='A Facturar',
        default=True,
        tracking=True
    )
    
    # Estado
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('validated', 'Validada'),
        ('invoiced', 'Facturada'),
        ('cancelled', 'Cancelada')
    ], string='Estado', default='draft', required=True, tracking=True)
    
    # Comentarios
    notes = fields.Text(string='Notas')
    reader_comments = fields.Text(string='Comentarios del Lector')
    
    # Usuario
    user_id = fields.Many2one(
        'res.users',
        string='Lector',
        default=lambda self: self.env.user,
        tracking=True
    )
    
    # Campos técnicos
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company
    )

    @api.model
    def create(self, vals):
        if vals.get('name', _('Nuevo')) == _('Nuevo'):
            vals['name'] = self.env['ir.sequence'].next_by_code('water.reading') or _('Nuevo')
        return super(WaterReading, self).create(vals)

    @api.depends('meter_id', 'reading_date')
    def _compute_previous_reading(self):
        for reading in self:
            if reading.meter_id and reading.reading_date:
                previous = self.search([
                    ('meter_id', '=', reading.meter_id.id),
                    ('reading_date', '<', reading.reading_date),
                    ('state', 'in', ['validated', 'invoiced']),
                    ('id', '!=', reading.id)
                ], order='reading_date desc', limit=1)
                reading.previous_reading_id = previous.id if previous else False
            else:
                reading.previous_reading_id = False

    @api.depends('previous_reading_date', 'reading_date')
    def _compute_period_dates(self):
        for reading in self:
            if reading.previous_reading_date:
                reading.period_start_date = reading.previous_reading_date
            else:
                reading.period_start_date = reading.meter_id.installation_date or reading.reading_date
            reading.period_end_date = reading.reading_date

    @api.depends('period_start_date', 'period_end_date')
    def _compute_days_in_period(self):
        for reading in self:
            if reading.period_start_date and reading.period_end_date:
                delta = reading.period_end_date - reading.period_start_date
                reading.days_in_period = delta.days
            else:
                reading.days_in_period = 0

    @api.depends('reading_value', 'previous_reading_value')
    def _compute_consumption(self):
        for reading in self:
            if reading.previous_reading_value:
                reading.consumption = reading.reading_value - reading.previous_reading_value
            else:
                reading.consumption = reading.reading_value - (reading.meter_id.initial_reading or 0)

    @api.depends('meter_id')
    def _compute_average_consumption(self):
        for reading in self:
            if reading.meter_id:
                previous_readings = self.search([
                    ('meter_id', '=', reading.meter_id.id),
                    ('state', 'in', ['validated', 'invoiced']),
                    ('id', '!=', reading.id)
                ], limit=6, order='reading_date desc')
                
                if previous_readings:
                    avg = sum(previous_readings.mapped('consumption')) / len(previous_readings)
                    reading.average_consumption = avg
                else:
                    reading.average_consumption = 0
            else:
                reading.average_consumption = 0

    @api.depends('consumption', 'meter_state')
    def _compute_consumption_to_invoice(self):
        for reading in self:
            if reading.meter_state == 'normal':
                reading.consumption_to_invoice = reading.consumption
            else:
                # Si el contador está averiado, usar promedio
                reading.consumption_to_invoice = reading.average_consumption

    @api.depends('invoice_id')
    def _compute_invoiced(self):
        for reading in self:
            reading.invoiced = bool(reading.invoice_id)

    @api.constrains('reading_value', 'previous_reading_value')
    def _check_reading_value(self):
        for reading in self:
            if reading.previous_reading_value and reading.reading_value < reading.previous_reading_value:
                raise ValidationError(
                    _('La lectura actual (%s m³) no puede ser menor que la lectura anterior (%s m³).') % 
                    (reading.reading_value, reading.previous_reading_value)
                )

    @api.onchange('consumption', 'average_consumption')
    def _onchange_consumption(self):
        """Detectar consumos anormales"""
        if self.consumption and self.average_consumption:
            # Alerta si el consumo es 50% mayor al promedio
            if self.consumption > (self.average_consumption * 1.5):
                self.has_incident = True
                self.incident_type = 'high_consumption'
                return {
                    'warning': {
                        'title': _('Consumo Elevado'),
                        'message': _('El consumo actual (%s m³) es significativamente mayor al promedio (%s m³).') % 
                                 (self.consumption, self.average_consumption)
                    }
                }
            # Alerta si el consumo es muy bajo
            elif self.consumption < (self.average_consumption * 0.3) and self.average_consumption > 0:
                self.has_incident = True
                self.incident_type = 'low_consumption'

    def action_validate(self):
        """Validar lectura"""
        for reading in self:
            if reading.state != 'draft':
                raise UserError(_('Solo se pueden validar lecturas en borrador.'))
            
            # Verificar que no haya lecturas posteriores validadas
            future_readings = self.search([
                ('meter_id', '=', reading.meter_id.id),
                ('reading_date', '>', reading.reading_date),
                ('state', 'in', ['validated', 'invoiced'])
            ])
            if future_readings:
                raise UserError(
                    _('No se puede validar esta lectura porque existen lecturas posteriores ya validadas.')
                )
            
            reading.write({
                'state': 'validated',
                'visited': True
            })

    def action_cancel(self):
        """Cancelar lectura"""
        for reading in self:
            if reading.state == 'invoiced':
                raise UserError(_('No se puede cancelar una lectura que ya ha sido facturada.'))
            reading.state = 'cancelled'

    def action_set_to_draft(self):
        """Volver a borrador"""
        for reading in self:
            if reading.state == 'invoiced':
                raise UserError(_('No se puede volver a borrador una lectura facturada.'))
            reading.state = 'draft'

    def action_create_invoice(self):
        """Crear factura desde la lectura"""
        self.ensure_one()
        if self.state != 'validated':
            raise UserError(_('Solo se pueden facturar lecturas validadas.'))
        if self.invoiced:
            raise UserError(_('Esta lectura ya ha sido facturada.'))
        
        return {
            'name': _('Generar Factura'),
            'type': 'ir.actions.act_window',
            'res_model': 'water.invoice.generate.wizard',
            'view_mode': 'form',
            'context': {
                'default_reading_ids': [(6, 0, [self.id])],
            },
            'target': 'new'
        }


class WaterBillingPeriod(models.Model):
    _name = 'water.billing.period'
    _description = 'Período de Facturación'
    _order = 'date_start desc'

    name = fields.Char(
        string='Nombre',
        required=True
    )
    
    code = fields.Char(
        string='Código',
        required=True
    )
    
    date_start = fields.Date(
        string='Fecha Inicio',
        required=True
    )
    
    date_end = fields.Date(
        string='Fecha Fin',
        required=True
    )
    
    reading_ids = fields.One2many(
        'water.reading',
        'billing_period_id',
        string='Lecturas'
    )
    
    reading_count = fields.Integer(
        string='Nº Lecturas',
        compute='_compute_reading_count'
    )
    
    state = fields.Selection([
        ('open', 'Abierto'),
        ('closed', 'Cerrado')
    ], string='Estado', default='open', required=True)
    
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company
    )

    @api.depends('reading_ids')
    def _compute_reading_count(self):
        for period in self:
            period.reading_count = len(period.reading_ids)

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for period in self:
            if period.date_end < period.date_start:
                raise ValidationError(
                    _('La fecha de fin no puede ser anterior a la fecha de inicio.')
                )

    def action_close_period(self):
        """Cerrar período"""
        self.write({'state': 'closed'})

    def action_open_period(self):
        """Abrir período"""
        self.write({'state': 'open'})
