# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime

class WaterInvoiceGenerateWizard(models.TransientModel):
    _name = 'water.invoice.generate.wizard'
    _description = 'Asistente de Generación de Facturas'

    # Filtros
    reading_ids = fields.Many2many(
        'water.reading',
        string='Lecturas',
        domain=[('state', '=', 'validated'), ('invoiced', '=', False)]
    )
    
    route_id = fields.Many2one(
        'water.route',
        string='Ruta'
    )
    
    billing_period_id = fields.Many2one(
        'water.billing.period',
        string='Período de Facturación'
    )
    
    partner_ids = fields.Many2many(
        'res.partner',
        string='Clientes',
        domain=[('is_water_customer', '=', True)]
    )
    
    date_from = fields.Date(
        string='Desde Fecha'
    )
    
    date_to = fields.Date(
        string='Hasta Fecha'
    )
    
    invoice_date = fields.Date(
        string='Fecha de Factura',
        required=True,
        default=fields.Date.context_today
    )
    
    # Tarifas
    tariff_ids = fields.Many2many(
        'water.tariff',
        string='Tarifas a Aplicar',
        required=True
    )
    
    apply_fixed_fee = fields.Boolean(
        string='Aplicar Cuota Fija',
        default=True
    )
    
    # Opciones
    group_by_partner = fields.Boolean(
        string='Agrupar por Cliente',
        default=True,
        help='Genera una factura por cliente con todas sus propiedades'
    )
    
    auto_post = fields.Boolean(
        string='Publicar Automáticamente',
        default=False
    )
    
    create_account_move = fields.Boolean(
        string='Crear Asiento Contable',
        default=False
    )
    
    # Resultados
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('done', 'Completado')
    ], default='draft')
    
    result_message = fields.Text(
        string='Resultado',
        readonly=True
    )
    
    invoices_created = fields.Integer(
        string='Facturas Creadas',
        readonly=True
    )
    
    invoice_ids = fields.Many2many(
        'water.invoice',
        string='Facturas Generadas',
        readonly=True
    )

    @api.onchange('route_id', 'billing_period_id', 'date_from', 'date_to')
    def _onchange_filters(self):
        """Actualizar lecturas según filtros"""
        domain = [('state', '=', 'validated'), ('invoiced', '=', False)]
        
        if self.route_id:
            domain.append(('route_id', '=', self.route_id.id))
        
        if self.billing_period_id:
            domain.append(('billing_period_id', '=', self.billing_period_id.id))
        
        if self.date_from:
            domain.append(('reading_date', '>=', self.date_from))
        
        if self.date_to:
            domain.append(('reading_date', '<=', self.date_to))
        
        readings = self.env['water.reading'].search(domain)
        self.reading_ids = readings

    def action_generate_invoices(self):
        """Generar facturas"""
        self.ensure_one()
        
        if not self.reading_ids:
            raise UserError(_('No hay lecturas seleccionadas para facturar.'))
        
        if not self.tariff_ids:
            raise UserError(_('Debe seleccionar al menos una tarifa.'))
        
        Invoice = self.env['water.invoice']
        InvoiceLine = self.env['water.invoice.line']
        
        created_invoices = self.env['water.invoice']
        invoices_count = 0
        
        try:
            if self.group_by_partner:
                # Agrupar lecturas por cliente
                readings_by_partner = {}
                for reading in self.reading_ids:
                    partner_id = reading.partner_id.id
                    if partner_id not in readings_by_partner:
                        readings_by_partner[partner_id] = []
                    readings_by_partner[partner_id].append(reading)
                
                # Crear una factura por cliente
                for partner_id, readings in readings_by_partner.items():
                    invoice = self._create_invoice_for_readings(readings)
                    if invoice:
                        created_invoices |= invoice
                        invoices_count += 1
            else:
                # Crear una factura por lectura
                for reading in self.reading_ids:
                    invoice = self._create_invoice_for_readings([reading])
                    if invoice:
                        created_invoices |= invoice
                        invoices_count += 1
            
            # Publicar facturas si está configurado
            if self.auto_post:
                created_invoices.action_post()
            
            result_msg = _('Generación completada:\n')
            result_msg += _('- Facturas creadas: %s\n') % invoices_count
            result_msg += _('- Lecturas facturadas: %s\n') % len(self.reading_ids)
            result_msg += _('- Importe total: %.2f €\n') % sum(created_invoices.mapped('amount_total'))
            
            self.write({
                'state': 'done',
                'result_message': result_msg,
                'invoices_created': invoices_count,
                'invoice_ids': [(6, 0, created_invoices.ids)]
            })
            
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'water.invoice.generate.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }
            
        except Exception as e:
            raise UserError(_('Error al generar facturas: %s') % str(e))

    def _create_invoice_for_readings(self, readings):
        """Crear factura para un conjunto de lecturas"""
        if not readings:
            return False
        
        # Tomar datos del primer reading
        first_reading = readings[0]
        partner = first_reading.partner_id
        property_obj = first_reading.property_id
        
        # Calcular fechas del período
        period_start = min(readings.mapped('period_start_date'))
        period_end = max(readings.mapped('period_end_date'))
        
        # Crear factura
        invoice_vals = {
            'partner_id': partner.id,
            'property_id': property_obj.id,
            'meter_id': first_reading.meter_id.id,
            'invoice_date': self.invoice_date,
            'period_start_date': period_start,
            'period_end_date': period_end,
            'billing_period_id': self.billing_period_id.id if self.billing_period_id else False,
            'previous_reading': first_reading.previous_reading_value,
            'current_reading': first_reading.reading_value,
        }
        
        invoice = self.env['water.invoice'].create(invoice_vals)
        
        # Asociar lecturas a la factura
        readings.write({'invoice_id': invoice.id})
        
        # Calcular consumo total
        total_consumption = sum(readings.mapped('consumption_to_invoice'))
        
        # Crear líneas de factura por cada tarifa
        for tariff in self.tariff_ids:
            # Calcular importe según tarifa
            calculation = tariff.calculate_amount(
                consumption=total_consumption,
                places=property_obj.places or 1,
                months=1
            )
            
            # Línea de cuota fija
            if self.apply_fixed_fee and tariff.fixed_fee > 0:
                self.env['water.invoice.line'].create({
                    'invoice_id': invoice.id,
                    'tariff_id': tariff.id,
                    'description': _('%s - Cuota Fija') % tariff.name,
                    'quantity': 1,
                    'price_unit': tariff.fixed_fee,
                    'sequence': 10
                })
            
            # Línea de consumo
            if total_consumption > 0 and tariff.unit_price > 0:
                self.env['water.invoice.line'].create({
                    'invoice_id': invoice.id,
                    'tariff_id': tariff.id,
                    'description': _('%s - Consumo (%s m³)') % (tariff.name, total_consumption),
                    'quantity': total_consumption,
                    'price_unit': tariff.unit_price,
                    'sequence': 20
                })
        
        return invoice

    def action_view_invoices(self):
        """Ver facturas generadas"""
        self.ensure_one()
        
        return {
            'name': _('Facturas Generadas'),
            'type': 'ir.actions.act_window',
            'res_model': 'water.invoice',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
        }
