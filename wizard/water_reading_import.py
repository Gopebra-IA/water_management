# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import base64
import io
import xlrd
from datetime import datetime

class WaterReadingImportWizard(models.TransientModel):
    _name = 'water.reading.import.wizard'
    _description = 'Asistente de Importación de Lecturas'

    file = fields.Binary(
        string='Archivo Excel',
        required=True,
        help='Archivo Excel con las lecturas a importar'
    )
    
    filename = fields.Char(string='Nombre del Archivo')
    
    reading_date = fields.Date(
        string='Fecha de Lectura',
        required=True,
        default=fields.Date.context_today
    )
    
    route_id = fields.Many2one(
        'water.route',
        string='Ruta',
        help='Filtrar por ruta específica'
    )
    
    billing_period_id = fields.Many2one(
        'water.billing.period',
        string='Período de Facturación'
    )
    
    validate_readings = fields.Boolean(
        string='Validar Lecturas Automáticamente',
        default=False
    )
    
    update_existing = fields.Boolean(
        string='Actualizar Lecturas Existentes',
        default=False,
        help='Si existe una lectura para la misma propiedad y fecha, se actualizará'
    )
    
    # Resultados de la importación
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('done', 'Completado')
    ], default='draft')
    
    result_message = fields.Text(
        string='Resultado',
        readonly=True
    )
    
    readings_created = fields.Integer(
        string='Lecturas Creadas',
        readonly=True
    )
    
    readings_updated = fields.Integer(
        string='Lecturas Actualizadas',
        readonly=True
    )
    
    readings_error = fields.Integer(
        string='Lecturas con Error',
        readonly=True
    )

    def action_import_readings(self):
        """Importar lecturas desde Excel"""
        self.ensure_one()
        
        if not self.file:
            raise UserError(_('Debe seleccionar un archivo.'))
        
        try:
            # Decodificar archivo
            file_data = base64.b64decode(self.file)
            workbook = xlrd.open_workbook(file_contents=file_data)
            sheet = workbook.sheet_by_index(0)
            
            created = 0
            updated = 0
            errors = 0
            error_messages = []
            
            Reading = self.env['water.reading']
            Property = self.env['water.property']
            
            # Procesar filas (saltar encabezado)
            for row_idx in range(1, sheet.nrows):
                try:
                    row = sheet.row_values(row_idx)
                    
                    # Formato esperado: Código Propiedad | Lectura | Observaciones
                    property_code = str(row[0]).strip()
                    reading_value = float(row[1]) if row[1] else 0.0
                    observations = str(row[2]).strip() if len(row) > 2 and row[2] else ''
                    
                    # Buscar propiedad
                    property_obj = Property.search([('code', '=', property_code)], limit=1)
                    
                    if not property_obj:
                        errors += 1
                        error_messages.append(_('Fila %s: Propiedad %s no encontrada') % (row_idx + 1, property_code))
                        continue
                    
                    if not property_obj.active_meter_id:
                        errors += 1
                        error_messages.append(_('Fila %s: La propiedad %s no tiene contador activo') % (row_idx + 1, property_code))
                        continue
                    
                    # Verificar si existe lectura
                    existing_reading = Reading.search([
                        ('property_id', '=', property_obj.id),
                        ('reading_date', '=', self.reading_date)
                    ], limit=1)
                    
                    reading_vals = {
                        'property_id': property_obj.id,
                        'meter_id': property_obj.active_meter_id.id,
                        'partner_id': property_obj.partner_id.id,
                        'reading_date': self.reading_date,
                        'reading_value': reading_value,
                        'notes': observations,
                        'route_id': self.route_id.id if self.route_id else property_obj.route_id.id,
                        'billing_period_id': self.billing_period_id.id if self.billing_period_id else False,
                        'visited': True,
                    }
                    
                    if existing_reading and self.update_existing:
                        existing_reading.write(reading_vals)
                        updated += 1
                    elif not existing_reading:
                        reading = Reading.create(reading_vals)
                        if self.validate_readings:
                            reading.action_validate()
                        created += 1
                    else:
                        errors += 1
                        error_messages.append(_('Fila %s: Ya existe lectura para %s en esta fecha') % (row_idx + 1, property_code))
                
                except Exception as e:
                    errors += 1
                    error_messages.append(_('Fila %s: Error - %s') % (row_idx + 1, str(e)))
            
            # Preparar mensaje de resultado
            result_msg = _('Importación completada:\n')
            result_msg += _('- Lecturas creadas: %s\n') % created
            result_msg += _('- Lecturas actualizadas: %s\n') % updated
            result_msg += _('- Errores: %s\n') % errors
            
            if error_messages:
                result_msg += _('\nDetalles de errores:\n')
                result_msg += '\n'.join(error_messages[:20])  # Mostrar solo primeros 20 errores
                if len(error_messages) > 20:
                    result_msg += _('\n... y %s errores más') % (len(error_messages) - 20)
            
            self.write({
                'state': 'done',
                'result_message': result_msg,
                'readings_created': created,
                'readings_updated': updated,
                'readings_error': errors
            })
            
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'water.reading.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }
            
        except Exception as e:
            raise UserError(_('Error al procesar el archivo: %s') % str(e))

    def action_view_readings(self):
        """Ver lecturas importadas"""
        self.ensure_one()
        
        return {
            'name': _('Lecturas Importadas'),
            'type': 'ir.actions.act_window',
            'res_model': 'water.reading',
            'view_mode': 'tree,form',
            'domain': [('reading_date', '=', self.reading_date)],
            'context': {'create': False}
        }
