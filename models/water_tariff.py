# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class WaterTariff(models.Model):
    _name = 'water.tariff'
    _description = 'Tarifa de Agua'
    _order = 'tariff_type, sequence, code'

    name = fields.Char(
        string='Nombre',
        required=True,
        translate=True
    )
    
    code = fields.Char(
        string='Código',
        required=True,
        copy=False
    )
    
    tariff_type = fields.Selection([
        ('consumption', 'Consumo'),
        ('canon', 'Canon'),
        ('service', 'Servicio')
    ], string='Tipo Tarifa', required=True, default='consumption')
    
    # Precio
    fixed_fee = fields.Float(
        string='Cuota Fija (€)',
        digits='Product Price',
        default=0.0
    )
    
    unit_price = fields.Float(
        string='Precio Unitario (€/m³)',
        digits='Product Price',
        default=0.0
    )
    
    # Tramos de consumo
    tier_ids = fields.One2many(
        'water.tariff.tier',
        'tariff_id',
        string='Tramos de Consumo'
    )
    
    # IVA
    tax_id = fields.Many2one(
        'account.tax',
        string='Impuesto',
        domain=[('type_tax_use', '=', 'sale')]
    )
    
    iva_percentage = fields.Float(
        string='% IVA',
        default=10.0
    )
    
    # Configuración
    scale_by_places = fields.Boolean(
        string='Escalar por Plazas',
        default=False,
        help='Multiplica el consumo por el número de plazas'
    )
    
    scale_by_months = fields.Boolean(
        string='Escalar por Meses',
        default=False
    )
    
    apply_to_same_tier = fields.Boolean(
        string='Aplicar Consumo Sobre Mismo Tramo',
        default=False
    )
    
    # Alertas
    max_m3_alert = fields.Float(
        string='Máximo m³ para Avisar',
        default=1000.0
    )
    
    min_m3_alert = fields.Float(
        string='Mínimo m³ para Avisar',
        default=0.0
    )
    
    # Contabilidad
    account_id = fields.Many2one(
        'account.account',
        string='Cuenta Contable',
        domain=[('deprecated', '=', False)]
    )
    
    # Texto legal
    approval_text = fields.Text(
        string='Texto de Aprobación',
        help='Texto legal que aparece en la factura'
    )
    
    # Estado
    active = fields.Boolean(default=True)
    
    sequence = fields.Integer(
        string='Secuencia',
        default=10
    )
    
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company
    )
    
    notes = fields.Text(string='Notas')

    _sql_constraints = [
        ('code_unique', 'unique(code)', 'El código de la tarifa debe ser único!')
    ]

    def calculate_amount(self, consumption, places=1, months=1):
        """
        Calcula el importe según la tarifa
        :param consumption: Consumo en m³
        :param places: Número de plazas
        :param months: Número de meses
        :return: dict con base_amount, tax_amount, total_amount
        """
        self.ensure_one()
        
        # Ajustar consumo según configuración
        adjusted_consumption = consumption
        if self.scale_by_places:
            adjusted_consumption *= places
        if self.scale_by_months:
            adjusted_consumption *= months
        
        # Calcular según tramos o precio único
        if self.tier_ids:
            base_amount = self._calculate_tiered_amount(adjusted_consumption)
        else:
            base_amount = self.fixed_fee + (adjusted_consumption * self.unit_price)
        
        # Calcular impuestos
        tax_amount = base_amount * (self.iva_percentage / 100)
        total_amount = base_amount + tax_amount
        
        return {
            'base_amount': base_amount,
            'tax_amount': tax_amount,
            'total_amount': total_amount,
            'consumption': adjusted_consumption
        }
    
    def _calculate_tiered_amount(self, consumption):
        """Calcula el importe según tramos de consumo"""
        amount = self.fixed_fee
        remaining_consumption = consumption
        
        for tier in self.tier_ids.sorted('from_m3'):
            if remaining_consumption <= 0:
                break
            
            tier_consumption = 0
            if tier.to_m3 == 0:  # Último tramo sin límite
                tier_consumption = remaining_consumption
            else:
                tier_range = tier.to_m3 - tier.from_m3
                tier_consumption = min(remaining_consumption, tier_range)
            
            amount += tier_consumption * tier.price_per_m3
            remaining_consumption -= tier_consumption
        
        return amount


class WaterTariffTier(models.Model):
    _name = 'water.tariff.tier'
    _description = 'Tramo de Tarifa de Agua'
    _order = 'tariff_id, from_m3'

    tariff_id = fields.Many2one(
        'water.tariff',
        string='Tarifa',
        required=True,
        ondelete='cascade'
    )
    
    name = fields.Char(
        string='Nombre',
        required=True
    )
    
    from_m3 = fields.Float(
        string='Desde (m³)',
        required=True,
        default=0.0
    )
    
    to_m3 = fields.Float(
        string='Hasta (m³)',
        default=0.0,
        help='0 = Sin límite'
    )
    
    price_per_m3 = fields.Float(
        string='Precio por m³ (€)',
        required=True,
        digits='Product Price'
    )
    
    sequence = fields.Integer(
        string='Secuencia',
        default=10
    )

    @api.constrains('from_m3', 'to_m3')
    def _check_tier_range(self):
        for tier in self:
            if tier.to_m3 > 0 and tier.from_m3 >= tier.to_m3:
                raise ValidationError(
                    _('El valor "Desde" debe ser menor que "Hasta".')
                )
