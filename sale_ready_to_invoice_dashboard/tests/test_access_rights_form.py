# -*- coding: utf-8 -*-
################################################################################
#
#    AllyRoot Tech
#
#    Copyright (C) 2026-TODAY AllyRoot Tech (info@allyroottech.com).
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from lxml import etree

from odoo.addons.base.models.res_users import name_selection_groups
from odoo.tests import HttpCase, tagged
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools import convert_file

MODULE = 'sale_ready_to_invoice_dashboard'
SEE_ALL = f'{MODULE}.group_ready_to_invoice_see_all'
CATEGORY = f'{MODULE}.module_category_ready_to_invoice'
SECURITY_FILE = 'security/sale_ready_to_invoice_security.xml'


@tagged('post_install', '-at_install')
class TestSeeAllOnUserForm(TransactionCase):
    """The "See All Salespersons" group must be grantable from the user
    form's Access Rights tab. Odoo 18 renders one selection per category,
    under the section of the category's parent."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group = cls.env.ref(SEE_ALL)
        cls.category = cls.env.ref(CATEGORY)
        cls.salesman = new_test_user(cls.env, 'rti_form_salesman', groups='sales_team.group_sale_salesman')
        cls.field_name = name_selection_groups(cls.group.ids)

    def test_group_has_own_category_under_sales(self):
        self.assertEqual(self.group.category_id, self.category)
        self.assertEqual(self.category.parent_id, self.env.ref('base.module_category_sales'))
        self.assertEqual(self.category.name, 'Ready to Invoice')
        self.assertEqual(self.env['res.groups'].search([('category_id', '=', self.category.id)]), self.group,
                         "single option besides 'not granted'")
        self.assertEqual(self.group.full_name, 'Ready to Invoice / See All Salespersons')
        # semantics unchanged: no implied groups, widening done by the ir.rule
        self.assertFalse(self.group.implied_ids)
        self.assertEqual(self.env.ref(f'{MODULE}.sale_order_ready_to_invoice_rule_see_all').groups, self.group)
        # the core Sales selection is left alone
        sales_category = self.env.ref('base.module_category_sales_sales')
        self.assertNotIn(self.group, self.env['res.groups'].search([('category_id', '=', sales_category.id)]))

    def test_user_form_exposes_selection_in_sales_section(self):
        admin = self.env.ref('base.user_admin')
        Users = self.env['res.users'].with_user(admin)
        groups_by_app = self.env['res.groups'].get_groups_by_application()
        entry = next(t for t in groups_by_app if t[0] == self.category)
        self.assertEqual(entry[1], 'selection', "a selection, not debug-only checkboxes")
        self.assertEqual(entry[3][1], 'Sales', "listed in the Sales section")
        form = self.env.ref('base.view_users_form')
        arch = etree.fromstring(Users.get_views([(form.id, 'form')])['views']['form']['arch'])
        nodes = arch.xpath(f"//page[@name='access_rights']//field[@name='{self.field_name}']")
        self.assertTrue(nodes, "selection is on the Access Rights tab")
        self.assertNotIn('groups', nodes[0].attrib, "visible without debug mode")
        field = Users.fields_get([self.field_name])[self.field_name]
        self.assertEqual(field['string'], 'Ready to Invoice')
        self.assertEqual([label for _value, label in field['selection'] if _value], ['See All Salespersons'])

    def test_assign_through_access_rights_field(self):
        admin = self.env.ref('base.user_admin')
        user = self.salesman.with_user(admin)
        self.assertFalse(user.has_group(SEE_ALL))
        user.write({self.field_name: self.group.id})
        self.assertTrue(self.salesman.has_group(SEE_ALL))
        self.assertTrue(self.salesman.has_group('sales_team.group_sale_salesman'))
        # back to "not granted"
        user.write({self.field_name: False})
        self.assertFalse(self.salesman.has_group(SEE_ALL))

    def test_upgrade_keeps_members_and_xmlid(self):
        self.salesman.groups_id += self.group
        group_id = self.group.id
        # simulate a category-less definition, then upgrade (-u)
        self.group.write({'category_id': False, 'name': 'Ready to Invoice: See All Salespersons'})
        convert_file(self.env, MODULE, SECURITY_FILE, {}, mode='update', noupdate=False)
        group = self.env.ref(SEE_ALL)
        self.assertEqual(group.id, group_id, "same record, same xmlid")
        self.assertEqual(group.category_id, self.category)
        self.assertEqual(group.name, 'See All Salespersons')
        self.assertIn(self.salesman, group.users)
        self.assertTrue(self.salesman.has_group(SEE_ALL))


@tagged('post_install', '-at_install')
class TestSeeAllUserFormTour(HttpCase):

    def test_grant_see_all_from_user_form(self):
        user = new_test_user(self.env, 'rti_form_tour', name='RTI Form Tour User',
                             groups='sales_team.group_sale_salesman')
        self.assertFalse(user.has_group(SEE_ALL))
        self.start_tour(f'/odoo/action-base.action_res_users/{user.id}',
                        'sale_ready_to_invoice_user_form_tour', login='admin')
        self.assertTrue(user.has_group(SEE_ALL))
        self.assertTrue(user.has_group('sales_team.group_sale_salesman'))
