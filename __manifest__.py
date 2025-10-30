# -*- coding: utf-8 -*-
{
    'name': 'Gestión de Consumos de Agua',
    'version': '17.0.1.0.0',
    'category': 'Services/Water Management',
    'summary': 'Control de contadores, lecturas y facturación de agua',
    'description': '''
        Módulo completo para gestión de consumos de agua
        =================================================
        * Gestión de propiedades y contadores
        * Control de lecturas de consumo
        * Cálculo automático de facturas
        * Gestión de tarifas
        * Cambios de contadores por avería
        * Histórico completo de lecturas
        * Integración con res.partner
    ''',
    'author': 'Gopebra-IA',  # Cambiar por tu nombre
    'website': 'https://github.com/Gopebra-IA',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'account',
        'contacts',
        'mail',
        'web',
    ],
    'data': [
        # Security
        'security/water_security.xml',
        'security/ir.model.access.csv',
        
        # Data
        'data/water_data.xml',
        
        # Views
        'views/water_menus.xml',
        'views/res_partner_views.xml',
        'views/water_property_views.xml',
        'views/water_meter_views.xml',
        'views/water_tariff_views.xml',
        'views/water_reading_views.xml',
        'views/water_invoice_views.xml',
        'views/water_meter_change_views.xml',
        
        # Wizards
        'wizard/water_reading_import_views.xml',
        'wizard/water_invoice_generate_views.xml',
        'wizard/water_meter_change_wizard_views.xml',
    ],
    'demo': [],
    'assets': {
        'web.assets_backend': [
            # Aquí puedes agregar JS/CSS si lo necesitas
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
