# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError

class WaterInvoice(models.Model):
    _name = 'water.invoice'
    _description = 'Factura de Agua'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'invoice_date desc, name desc'

    name = fields.Char(
        string='Número',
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
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    partner_id = fields.Many2one(
        'res.partner',
        string='Cliente',
        required=True,
        tracking=True,
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    meter_id = fields.Many2one(
        'water.meter',
        string='Contador',
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    # Fechas
    invoice_date = fields.Date(
        string='Fecha Factura',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    period_start_date = fields.Date(
        string='Período Desde',
        required=True,
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    period_end_date = fields.Date(
        string='Período Hasta',
        required=True,
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    due_date = fields.Date(
        string='Fecha Vencimiento',
        compute='_compute_due_date',
        store=True
    )
    
    payment_date = fields.Date(
        string='Fecha Pago',
        tracking=True
    )
    
    # Período
    billing_period_id = fields.Many2one(
        'water.billing.period',
        string='Período Facturación'
    )
    
    period_name = fields.Char(
        string='Nombre Período',
        compute='_compute_period_name',
        store=True
    )
    
    # Lecturas
    reading_ids = fields.One2many(
        'water.reading',
        'invoice_id',
        string='Lecturas'
    )
    
    previous_reading = fields.Float(
        string='Lectura Anterior (m³)',
        digits=(12, 2),
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    current_reading = fields.Float(
        string='Lectura Actual (m³)',
        digits=(12, 2),
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    consumption = fields.Float(
        string='Consumo (m³)',
        compute='_compute_consumption',
        store=True,
        digits=(12, 2)
    )
    
    # Líneas de factura
    line_ids = fields.One2many(
        'water.invoice.line',
        'invoice_id',
        string='Líneas de Factura',
        states={'posted': [('readonly', True)], 'paid': [('readonly', True)]}
    )
    
    # Importes
    amount_untaxed = fields.Monetary(
        string='Base Imponible',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id'
    )
    
    amount_tax = fields.Monetary(
        string='Impuestos',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id'
    )
    
    amount_total = fields.Monetary(
        string='Total',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id',
        tracking=True
    )
    
    amount_residual = fields.Monetary(
        string='Importe Pendiente',
        compute='_compute_amount_residual',
        store=True,
        currency_field='currency_id'
    )
    
    # Factura contable
    account_move_id = fields.Many2one(
        'account.move',
        string='Factura Contable',
        readonly=True,
        copy=False
    )
    
    # Pago
    payment_state = fields.Selection([
        ('not_paid', 'No Pagado'),
        ('in_payment', 'En Proceso'),
        ('paid', 'Pagado'),
        ('partial', 'Parcialmente Pagado'),
        ('reversed', 'Revertido')
    ], string='Estado Pago', default='not_paid', tracking=True)
    
    payment_method = fields.Selection([
        ('bank_transfer', 'Transferencia'),
        ('direct_debit', 'Domiciliación'),
        ('cash', 'Efectivo'),
        ('card', 'Tarjeta'),
        ('other', 'Otro')
    ], string='Método de Pago')
    
    # Estado
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('posted', 'Publicada'),
        ('paid', 'Pagada'),
        ('cancelled', 'Cancelada')
    ], string='Estado', default='draft', required=True, tracking=True)
    
    # Ruta
    route_id = fields.Many2one(
        'water.route',
        string='Ruta',
        related='property_id.route_id',
        store=True
    )
    
    # Comentarios
    notes = fields.Text(string='Notas')
    tariff_comments = fields.Text(string='Comentarios Tarifas')
    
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
    
    user_id = fields.Many2one(
        'res.users',
        string='Responsable',
        default=lambda self: self.env.user,
        tracking=True
    )

    @api.model
    def create(self, vals):
        if vals.get('name', _('Nuevo')) == _('Nuevo'):
            vals['name'] = self.env['ir.sequence'].next_by_code('water.invoice') or _('Nuevo')
        return super(WaterInvoice, self).create(vals)

    @api.depends('invoice_date')
    def _compute_due_date(self):
        for invoice in self:
            if invoice.invoice_date:
                # Vencimiento a 30 días
                from datetime import timedelta
                invoice.due_date = invoice.invoice_date + timedelta(days=30)
            else:
                invoice.due_date = False

    @api.depends('period_start_date', 'period_end_date')
    def _compute_period_name(self):
        for invoice in self:
            if invoice.period_start_date and invoice.period_end_date:
                invoice.period_name = _('De %s a %s') % (
                    invoice.period_start_date.strftime('%d/%m/%Y'),
                    invoice.period_end_date.strftime('%d/%m/%Y')
                )
            else:
                invoice.period_name = ''

    @api.depends('current_reading', 'previous_reading')
    def _compute_consumption(self):
        for invoice in self:
            invoice.consumption = invoice.current_reading - invoice.previous_reading

    @api.depends('line_ids.price_subtotal', 'line_ids.price_tax')
    def _compute_amounts(self):
        for invoice in self:
            amount_untaxed = sum(invoice.line_ids.mapped('price_subtotal'))
            amount_tax = sum(invoice.line_ids.mapped('price_tax'))
            invoice.amount_untaxed = amount_untaxed
            invoice.amount_tax = amount_tax
            invoice.amount_total = amount_untaxed + amount_tax

    @api.depends('amount_total', 'payment_state')
    def _compute_amount_residual(self):
        for invoice in self:
            if invoice.payment_state == 'paid':
                invoice.amount_residual = 0.0
            else:
                invoice.amount_residual = invoice.amount_total

    def action_post(self):
        """Publicar factura"""
        for invoice in self:
            if invoice.state != 'draft':
                raise UserError(_('Solo se pueden publicar facturas en borrador.'))
            
            if not invoice.line_ids:
                raise UserError(_('No se puede publicar una factura sin líneas.'))
            
            # Crear factura contable si está configurado
            if self.env.company.water_create_account_move:
                invoice._create_account_move()
            
            invoice.write({
                'state': 'posted',
                'payment_state': 'not_paid'
            })

    def action_cancel(self):
        """Cancelar factura"""
        for invoice in self:
            if invoice.state == 'paid':
                raise UserError(_('No se puede cancelar una factura pagada.'))
            
            # Cancelar factura contable si existe
            if invoice.account_move_id and invoice.account_move_id.state == 'posted':
                invoice.account_move_id.button_cancel()
            
            # Liberar lecturas
            invoice.reading_ids.write({'invoice_id': False})
            
            invoice.state = 'cancelled'

    def action_set_to_draft(self):
        """Volver a borrador"""
        for invoice in self:
            if invoice.state == 'paid':
                raise UserError(_('No se puede volver a borrador una factura pagada.'))
            invoice.state = 'draft'

    def action_register_payment(self):
        """Registrar pago"""
        self.ensure_one()
        return {
            'name': _('Registrar Pago'),
            'type': 'ir.actions.act_window',
            'res_model': 'water.payment.register',
            'view_mode': 'form',
            'context': {
                'default_invoice_id': self.id,
                'default_amount': self.amount_residual,
            },
            'target': 'new'
        }

    def _create_account_move(self):
        """Crear asiento contable"""
        self.ensure_one()
        
        move_vals = {
            'move_type': 'out_invoice',
            'partner_id': self.partner_id.id,
            'invoice_date': self.invoice_date,
            'invoice_date_due': self.due_date,
            'ref': self.name,
            'invoice_line_ids': []
        }
        
        for line in self.line_ids:
            if line.tariff_id.account_id:
                move_line_vals = {
                    'name': line.description,
                    'quantity': line.quantity,
                    'price_unit': line.price_unit,
                    'account_id': line.tariff_id.account_id.id,
                    'tax_ids': [(6, 0, line.tariff_id.tax_id.ids)] if line.tariff_id.tax_id else False,
                }
                move_vals['invoice_line_ids'].append((0, 0, move_line_vals))
        
        if move_vals['invoice_line_ids']:
            move = self.env['account.move'].create(move_vals)
            move.action_post()
            self.account_move_id = move.id

    def action_view_account_move(self):
        """Ver factura contable"""
        self.ensure_one()
        if not self.account_move_id:
            raise UserError(_('No existe factura contable asociada.'))
        
        return {
            'name': _('Factura Contable'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': self.account_move_id.id,
            'view_mode': 'form',
            'target': 'current'
        }


class WaterInvoiceLine(models.Model):
    _name = 'water.invoice.line'
    _description = 'Línea de Factura de Agua'
    _order = 'invoice_id, sequence, id'

    invoice_id = fields.Many2one(
        'water.invoice',
        string='Factura',
        required=True,
        ondelete='cascade'
    )
    
    sequence = fields.Integer(
        string='Secuencia',
        default=10
    )
    
    tariff_id = fields.Many2one(
        'water.tariff',
        string='Tarifa',
        required=True
    )
    
    description = fields.Text(
        string='Descripción',
        required=True
    )
    
    quantity = fields.Float(
        string='Cantidad',
        digits=(12, 2),
        default=1.0
    )
    
    price_unit = fields.Float(
        string='Precio Unitario',
        digits='Product Price'
    )
    
    price_subtotal = fields.Monetary(
        string='Subtotal',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id'
    )
    
    tax_id = fields.Many2one(
        'account.tax',
        string='Impuesto',
        related='tariff_id.tax_id'
    )
    
    tax_amount = fields.Float(
        string='% Impuesto',
        related='tariff_id.iva_percentage'
    )
    
    price_tax = fields.Monetary(
        string='Impuestos',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id'
    )
    
    price_total = fields.Monetary(
        string='Total',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id'
    )
    
    currency_id = fields.Many2one(
        'res.currency',
        related='invoice_id.currency_id',
        store=True
    )

    @api.depends('quantity', 'price_unit', 'tax_amount')
    def _compute_amounts(self):
        for line in self:
            subtotal = line.quantity * line.price_unit
            tax = subtotal * (line.tax_amount / 100)
            line.price_subtotal = subtotal
            line.price_tax = tax
            line.price_total = subtotal + tax

    @api.onchange('tariff_id')
    def _onchange_tariff_id(self):
        if self.tariff_id:
            self.description = self.tariff_id.name
            self.price_unit = self.tariff_id.unit_price
