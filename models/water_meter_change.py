# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError

class WaterMeterChange(models.Model):
    _name = 'water.meter.change'
    _description = 'Cambio de Contador'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'change_date desc'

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
        tracking=True
    )
    
    partner_id = fields.Many2one(
        'res.partner',
        string='Cliente',
        related='property_id.partner_id',
        store=True
    )
    
    # Contador antiguo
    old_meter_id = fields.Many2one(
        'water.meter',
        string='Contador Antiguo',
        required=True,
        tracking=True
    )
    
    old_meter_serial = fields.Char(
        string='Serie Contador Antiguo',
        related='old_meter_id.serial_number',
        store=True
    )
    
    old_meter_reading = fields.Float(
        string='Última Lectura Contador Antiguo (m³)',
        required=True,
        digits=(12, 2),
        tracking=True
    )
    
    # Contador nuevo
    new_meter_id = fields.Many2one(
        'water.meter',
        string='Contador Nuevo',
        tracking=True
    )
    
    new_meter_serial = fields.Char(
        string='Serie Contador Nuevo',
        related='new_meter_id.serial_number',
        store=True
    )
    
    new_meter_initial_reading = fields.Float(
        string='Lectura Inicial Contador Nuevo (m³)',
        default=0.0,
        digits=(12, 2),
        tracking=True
    )
    
    # Fechas
    change_date = fields.Date(
        string='Fecha de Cambio',
        required=True,
        default=fields.Date.context_today,
        tracking=True
    )
    
    scheduled_date = fields.Date(
        string='Fecha Programada'
    )
    
    # Motivo del cambio
    reason = fields.Selection([
        ('broken', 'Avería'),
        ('maintenance', 'Mantenimiento'),
        ('calibration', 'Calibración'),
        ('upgrade', 'Actualización'),
        ('other', 'Otro')
    ], string='Motivo', required=True, default='broken', tracking=True)
    
    reason_description = fields.Text(
        string='Descripción del Motivo'
    )
    
    # Información técnica
    old_meter_diameter = fields.Integer(
        string='Diámetro Antiguo (mm)',
        related='old_meter_id.diameter',
        store=True
    )
    
    new_meter_diameter = fields.Integer(
        string='Diámetro Nuevo (mm)',
        related='new_meter_id.diameter',
        store=True
    )
    
    # Técnico
    technician_id = fields.Many2one(
        'res.users',
        string='Técnico',
        default=lambda self: self.env.user,
        tracking=True
    )
    
    # Costes
    cost = fields.Monetary(
        string='Coste',
        currency_field='currency_id'
    )
    
    invoice_customer = fields.Boolean(
        string='Facturar al Cliente',
        default=False
    )
    
    # Estado
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('scheduled', 'Programado'),
        ('in_progress', 'En Proceso'),
        ('done', 'Realizado'),
        ('cancelled', 'Cancelado')
    ], string='Estado', default='draft', required=True, tracking=True)
    
    # Documentación
    photos = fields.Binary(
        string='Fotos'
    )
    
    work_order = fields.Binary(
        string='Orden de Trabajo'
    )
    
    # Comentarios
    notes = fields.Text(string='Notas')
    internal_notes = fields.Text(string='Notas Internas')
    
    # Campos técnicos
    currency_id = fields.Many2one(
        'res.currency',
        string='Moneda',
        default=lambda self: self.env.company.currency_id
    )
    
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company
    )

    @api.model
    def create(self, vals):
        if vals.get('name', _('Nuevo')) == _('Nuevo'):
            vals['name'] = self.env['ir.sequence'].next_by_code('water.meter.change') or _('Nuevo')
        return super(WaterMeterChange, self).create(vals)

    @api.constrains('old_meter_id', 'new_meter_id')
    def _check_meters(self):
        for change in self:
            if change.new_meter_id and change.old_meter_id.id == change.new_meter_id.id:
                raise ValidationError(
                    _('El contador nuevo no puede ser el mismo que el contador antiguo.')
                )

    def action_schedule(self):
        """Programar cambio"""
        self.write({'state': 'scheduled'})

    def action_start(self):
        """Iniciar cambio"""
        self.write({'state': 'in_progress'})

    def action_complete(self):
        """Completar cambio de contador"""
        for change in self:
            if change.state != 'in_progress':
                raise UserError(_('Solo se pueden completar cambios en proceso.'))
            
            if not change.new_meter_id:
                raise UserError(_('Debe especificar el contador nuevo.'))
            
            # Crear lectura final del contador antiguo
            self.env['water.reading'].create({
                'property_id': change.property_id.id,
                'meter_id': change.old_meter_id.id,
                'partner_id': change.partner_id.id,
                'reading_date': change.change_date,
                'reading_value': change.old_meter_reading,
                'meter_state': 'replaced',
                'notes': _('Lectura final por cambio de contador: %s') % change.name,
                'state': 'validated'
            })
            
            # Actualizar contador antiguo
            change.old_meter_id.write({
                'state': 'removed',
                'removal_date': change.change_date,
                'replaced_by_id': change.new_meter_id.id,
                'notes': (change.old_meter_id.notes or '') + '\n' + 
                        _('Retirado el %s. Motivo: %s') % (change.change_date, dict(change._fields['reason'].selection).get(change.reason))
            })
            
            # Configurar contador nuevo
            change.new_meter_id.write({
                'property_id': change.property_id.id,
                'installation_date': change.change_date,
                'initial_reading': change.new_meter_initial_reading,
                'state': 'active',
                'replaces_id': change.old_meter_id.id,
                'notes': (change.new_meter_id.notes or '') + '\n' + 
                        _('Instalado el %s. Reemplaza a: %s') % (change.change_date, change.old_meter_id.serial_number)
            })
            
            # Crear lectura inicial del contador nuevo
            self.env['water.reading'].create({
                'property_id': change.property_id.id,
                'meter_id': change.new_meter_id.id,
                'partner_id': change.partner_id.id,
                'reading_date': change.change_date,
                'reading_value': change.new_meter_initial_reading,
                'notes': _('Lectura inicial por instalación. Cambio: %s') % change.name,
                'state': 'validated'
            })
            
            change.write({'state': 'done'})
            
            # Enviar notificación
            change.message_post(
                body=_('Cambio de contador completado exitosamente.<br/>'
                      'Contador antiguo: %s (Lectura final: %s m³)<br/>'
                      'Contador nuevo: %s (Lectura inicial: %s m³)') % (
                    change.old_meter_serial,
                    change.old_meter_reading,
                    change.new_meter_serial,
                    change.new_meter_initial_reading
                )
            )

    def action_cancel(self):
        """Cancelar cambio"""
        for change in self:
            if change.state == 'done':
                raise UserError(_('No se puede cancelar un cambio completado.'))
            change.state = 'cancelled'

    def action_set_to_draft(self):
        """Volver a borrador"""
        for change in self:
            if change.state == 'done':
                raise UserError(_('No se puede volver a borrador un cambio completado.'))
            change.state = 'draft'
