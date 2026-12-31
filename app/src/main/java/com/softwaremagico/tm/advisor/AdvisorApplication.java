/*
 *  Copyright (C) 2026 Softwaremagico
 *
 *  This software is designed by Jorge Hortelano Otero. Jorge Hortelano Otero  <softwaremagico@gmail.com> Valencia (Spain).
 *
 *  This program is free software; you can redistribute it and/or modify it under  the terms of the GNU General Public License as published by the Free Software Foundation; either version 2 of the License, or (at your option) any later version.
 *
 *  This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License along with this Program; If not, see <http://www.gnu.org/licenses/gpl-3.0.html>.
 */

package com.softwaremagico.tm.advisor;

import android.app.Application;
import android.content.Context;

/**
 * Application entry point. Initializes the directory used by Log4j 2 for file logging before any logger is created.
 */
public class AdvisorApplication extends Application {

    public static final String LOG_DIR_PROPERTY = "advisor.log.dir";

    @Override
    protected void attachBaseContext(final Context base) {
        super.attachBaseContext(base);
        System.setProperty(LOG_DIR_PROPERTY, base.getCacheDir().getAbsolutePath());
    }
}
